# Reglas de colaboración en rohi-privado

En este repositorio trabajan dos personas, Fernando y Joaquín, cada una con su propia IA (Claude, Codex u otra). Estas reglas valen para todas las personas y todas las IAs.

1. **Antes de empezar**, haz `git pull` en `main`.
2. **Nunca hagas commit ni push directo a `main`.** Trabaja en una rama con tu nombre:
   - Fernando: `fernando/<tema>`
   - Joaquín: `joaquin/<tema>`
3. **Para juntar cambios**, abre un Pull Request a `main` y espera la revisión del otro antes de hacer merge.
4. **Reparto de carpetas:** cada uno trabaja en sus carpetas. No edites las carpetas del otro sin avisar.
   - Joaquín: _pendiente de definir_
   - Fernando: _pendiente de definir_
   - Compartidas (avisar antes de cambiar): _pendiente de definir_
5. **Antes de cada push**, haz `git pull --rebase origin main` para traer lo del otro y resolver conflictos en tu rama.

Las reglas propias de cada aplicación están en su carpeta, por ejemplo `apps/plataforma/CLAUDE.md`.
