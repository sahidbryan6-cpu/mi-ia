"""Modelo ÓMNIA web: decodificador con RMSNorm, RoPE por mitades, GQA y SwiGLU.
Debe coincidir exactamente con js/motor/cpu.js y js/motor/kernels.js."""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict

import torch
import torch.nn as nn
import torch.nn.functional as F


@dataclass
class Config:
    vocab: int = 16384
    d_modelo: int = 384
    n_capas: int = 8
    n_cabezas: int = 6
    n_cabezas_kv: int = 2
    d_ffn: int = 1024
    contexto: int = 2048
    rope_base: float = 10000.0
    eps: float = 1e-5
    embeddings_atados: bool = True
    rope_estilo: str = "mitades"

    def a_dict(self) -> dict:
        return asdict(self)


TALLAS = {
    "diminuto": Config(vocab=16384, d_modelo=384, n_capas=8, n_cabezas=6, n_cabezas_kv=2, d_ffn=1024, contexto=2048),
    "pequeno": Config(vocab=32768, d_modelo=768, n_capas=12, n_cabezas=12, n_cabezas_kv=4, d_ffn=2048, contexto=4096),
    "mediano": Config(vocab=32768, d_modelo=1024, n_capas=20, n_cabezas=16, n_cabezas_kv=4, d_ffn=2816, contexto=4096),
}


class RMSNorm(nn.Module):
    def __init__(self, d: int, eps: float):
        super().__init__()
        self.eps = eps
        self.peso = nn.Parameter(torch.ones(d))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        inv = torch.rsqrt(x.float().pow(2).mean(-1, keepdim=True) + self.eps)
        return (x.float() * inv).type_as(x) * self.peso


def tablas_rope(hd: int, contexto: int, base: float, dispositivo) -> tuple[torch.Tensor, torch.Tensor]:
    j = torch.arange(hd // 2, device=dispositivo, dtype=torch.float32)
    freq = base ** (-2.0 * j / hd)
    pos = torch.arange(contexto, device=dispositivo, dtype=torch.float32)
    ang = torch.outer(pos, freq)
    return ang.cos(), ang.sin()


def aplicar_rope(x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
    # x: (B, T, H, hd); rotación por mitades: (x1, x2) -> (x1 c - x2 s, x1 s + x2 c)
    mitad = x.shape[-1] // 2
    x1, x2 = x[..., :mitad], x[..., mitad:]
    c = cos[None, :, None, :]
    s = sin[None, :, None, :]
    return torch.cat([x1 * c - x2 * s, x1 * s + x2 * c], dim=-1)


class Atencion(nn.Module):
    def __init__(self, c: Config):
        super().__init__()
        self.c = c
        self.hd = c.d_modelo // c.n_cabezas
        self.wq = nn.Linear(c.d_modelo, c.d_modelo, bias=False)
        self.wk = nn.Linear(c.d_modelo, self.hd * c.n_cabezas_kv, bias=False)
        self.wv = nn.Linear(c.d_modelo, self.hd * c.n_cabezas_kv, bias=False)
        self.wo = nn.Linear(c.d_modelo, c.d_modelo, bias=False)

    def forward(self, x, cos, sin):
        B, T, _ = x.shape
        q = self.wq(x).view(B, T, self.c.n_cabezas, self.hd)
        k = self.wk(x).view(B, T, self.c.n_cabezas_kv, self.hd)
        v = self.wv(x).view(B, T, self.c.n_cabezas_kv, self.hd)
        q = aplicar_rope(q, cos[:T], sin[:T])
        k = aplicar_rope(k, cos[:T], sin[:T])
        rep = self.c.n_cabezas // self.c.n_cabezas_kv
        k = k.repeat_interleave(rep, dim=2)
        v = v.repeat_interleave(rep, dim=2)
        y = F.scaled_dot_product_attention(q.transpose(1, 2), k.transpose(1, 2), v.transpose(1, 2), is_causal=True)
        return self.wo(y.transpose(1, 2).reshape(B, T, -1))


class FFN(nn.Module):
    def __init__(self, c: Config):
        super().__init__()
        self.w1 = nn.Linear(c.d_modelo, c.d_ffn, bias=False)
        self.w3 = nn.Linear(c.d_modelo, c.d_ffn, bias=False)
        self.w2 = nn.Linear(c.d_ffn, c.d_modelo, bias=False)

    def forward(self, x):
        return self.w2(F.silu(self.w1(x)) * self.w3(x))


class Capa(nn.Module):
    def __init__(self, c: Config):
        super().__init__()
        self.norm_atn = RMSNorm(c.d_modelo, c.eps)
        self.atn = Atencion(c)
        self.norm_ffn = RMSNorm(c.d_modelo, c.eps)
        self.ffn = FFN(c)

    def forward(self, x, cos, sin):
        x = x + self.atn(self.norm_atn(x), cos, sin)
        return x + self.ffn(self.norm_ffn(x))


class Omnia(nn.Module):
    def __init__(self, c: Config):
        super().__init__()
        self.c = c
        self.tok_emb = nn.Embedding(c.vocab, c.d_modelo)
        self.capas = nn.ModuleList([Capa(c) for _ in range(c.n_capas)])
        self.norm_final = RMSNorm(c.d_modelo, c.eps)
        self.salida = None if c.embeddings_atados else nn.Linear(c.d_modelo, c.vocab, bias=False)
        cos, sin = tablas_rope(c.d_modelo // c.n_cabezas, c.contexto, c.rope_base, "cpu")
        self.register_buffer("cos", cos, persistent=False)
        self.register_buffer("sin", sin, persistent=False)
        self.apply(self._iniciar)
        for n, p in self.named_parameters():
            if n.endswith("wo.weight") or n.endswith("w2.weight"):
                nn.init.normal_(p, mean=0.0, std=0.02 / math.sqrt(2 * c.n_capas))

    @staticmethod
    def _iniciar(m):
        if isinstance(m, nn.Linear):
            nn.init.normal_(m.weight, mean=0.0, std=0.02)
        elif isinstance(m, nn.Embedding):
            nn.init.normal_(m.weight, mean=0.0, std=0.02)

    def forward(self, ids: torch.Tensor, objetivos: torch.Tensor | None = None, mascara: torch.Tensor | None = None):
        x = self.tok_emb(ids)
        for capa in self.capas:
            x = capa(x, self.cos, self.sin)
        x = self.norm_final(x)
        logits = x @ self.tok_emb.weight.T if self.salida is None else self.salida(x)
        if objetivos is None:
            return logits, None
        perdida = F.cross_entropy(logits.reshape(-1, logits.size(-1)).float(), objetivos.reshape(-1), reduction="none")
        if mascara is not None:
            m = mascara.reshape(-1).float()
            perdida = (perdida * m).sum() / m.sum().clamp(min=1.0)
        else:
            perdida = perdida.mean()
        return logits, perdida

    def contar_parametros(self) -> int:
        return sum(p.numel() for p in self.parameters())
