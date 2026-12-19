"""Cerebro tipo GPT (Transformer decodificador) escrito capa por capa.

PyTorch se usa solo como calculadora de matrices y para calcular gradientes;
la arquitectura y el entrenamiento son nuestros, y empieza con pesos aleatorios (no sabe nada).
"""
from __future__ import annotations

import math

import torch
from torch import nn
from torch.nn import functional as F


class Atencion(nn.Module):
    """Atención causal multi-cabeza: cada token mira solo a los anteriores."""

    def __init__(self, dim: int, cabezas: int, dropout: float):
        super().__init__()
        self.cabezas = cabezas
        self.qkv = nn.Linear(dim, 3 * dim, bias=False)
        self.salida = nn.Linear(dim, dim, bias=False)
        self.dropout = dropout

    def forward(self, x):
        b, t, d = x.shape
        q, k, v = self.qkv(x).split(d, dim=2)
        q, k, v = (z.view(b, t, self.cabezas, d // self.cabezas).transpose(1, 2) for z in (q, k, v))
        y = F.scaled_dot_product_attention(
            q, k, v, is_causal=True, dropout_p=self.dropout if self.training else 0.0
        )
        return self.salida(y.transpose(1, 2).contiguous().view(b, t, d))


class Bloque(nn.Module):
    def __init__(self, dim: int, cabezas: int, dropout: float):
        super().__init__()
        self.norma1 = nn.LayerNorm(dim)
        self.atencion = Atencion(dim, cabezas, dropout)
        self.norma2 = nn.LayerNorm(dim)
        self.mlp = nn.Sequential(nn.Linear(dim, 4 * dim), nn.GELU(), nn.Linear(4 * dim, dim), nn.Dropout(dropout))

    def forward(self, x):
        x = x + self.atencion(self.norma1(x))
        return x + self.mlp(self.norma2(x))


class GPT(nn.Module):
    def __init__(self, vocab: int, capas: int, cabezas: int, dim: int, contexto: int, dropout: float = 0.1):
        super().__init__()
        self.contexto = contexto
        self.tokens = nn.Embedding(vocab, dim)
        self.posiciones = nn.Embedding(contexto, dim)
        self.drop = nn.Dropout(dropout)
        self.bloques = nn.ModuleList(Bloque(dim, cabezas, dropout) for _ in range(capas))
        self.norma = nn.LayerNorm(dim)
        self.cabeza = nn.Linear(dim, vocab, bias=False)
        self.cabeza.weight = self.tokens.weight  # pesos compartidos: menos parámetros
        self.apply(self._iniciar)
        for nombre, p in self.named_parameters():
            if nombre.endswith("salida.weight") or nombre.endswith("mlp.2.weight"):
                nn.init.normal_(p, 0.0, 0.02 / math.sqrt(2 * capas))

    @staticmethod
    def _iniciar(m):
        if isinstance(m, (nn.Linear, nn.Embedding)):
            nn.init.normal_(m.weight, 0.0, 0.02)
        if isinstance(m, nn.Linear) and m.bias is not None:
            nn.init.zeros_(m.bias)

    def parametros(self) -> int:
        return sum(p.numel() for p in self.parameters()) - self.posiciones.weight.numel()

    def forward(self, idx, objetivos=None):
        t = idx.shape[1]
        pos = torch.arange(t, device=idx.device)
        x = self.drop(self.tokens(idx) + self.posiciones(pos))
        for bloque in self.bloques:
            x = bloque(x)
        logits = self.cabeza(self.norma(x))
        if objetivos is None:
            return logits, None
        perdida = F.cross_entropy(logits.view(-1, logits.size(-1)), objetivos.view(-1))
        return logits, perdida

    @torch.no_grad()
    def generar(self, idx, nuevos: int, temperatura: float = 0.8, top_k: int = 40, penalizar_repeticion: float = 1.15):
        """Genera token a token; devuelve cada token nuevo (para mostrarlo en vivo)."""
        self.eval()
        for _ in range(nuevos):
            ventana = idx[:, -self.contexto:]
            logits, _ = self(ventana)
            logits = logits[:, -1, :] / max(temperatura, 1e-5)
            if penalizar_repeticion != 1.0:
                vistos = torch.unique(ventana[0, -64:])
                valores = logits[0, vistos]
                logits[0, vistos] = torch.where(valores > 0, valores / penalizar_repeticion, valores * penalizar_repeticion)
            if top_k:
                v, _ = torch.topk(logits, min(top_k, logits.size(-1)))
                logits[logits < v[:, [-1]]] = -float("inf")
            siguiente = torch.multinomial(F.softmax(logits, dim=-1), 1)
            idx = torch.cat([idx, siguiente], dim=1)
            yield int(siguiente)
