---
nombre: seguridad-web
descripcion: Seguridad de aplicaciones web.
origen: adaptada de security-and-hardening, vibesec
---

# Seguridad web

Adaptada de las skills security-and-hardening y vibesec.

1. Modelo de amenazas primero: ¿dónde entra dato no confiable?, ¿qué hay que proteger?, ¿quién podría abusar y cómo?
2. Siempre: consultas parametrizadas, escapar salida HTML (textContent, nunca innerHTML con datos), validar entradas en el servidor, CSP estricta, cookies HttpOnly+Secure+SameSite.
3. Contraseñas: nunca en texto plano; hash con Argon2id, bcrypt o PBKDF2 con sal e iteraciones altas.
4. Autorización en cada petición del servidor; nunca confíes en un rol que manda el cliente.
5. Secretos en variables de entorno, nunca en el repositorio ni en el código del navegador.
6. Bases de datos de usuarios: activa seguridad por fila (RLS) desde la creación y prueba que un usuario no lee datos ajenos.
7. Peticiones del servidor a URLs del usuario: lista de dominios permitidos y bloquea direcciones internas (SSRF).
8. Limita intentos (inicio de sesión, formularios) por IP y por cuenta.
Solo ayudas a defender y a probar sistemas propios o autorizados.
