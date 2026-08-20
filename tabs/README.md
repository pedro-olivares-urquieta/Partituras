# Tabs

Genera **partitura arriba y tablatura de bajo abajo** a partir de un score estructurado.

Los PDF de `partituras/` son escaneos (imagen). No se pueden leer las notas con fiabilidad automática, así que el flujo es:

```
partituras/*.pdf          ← referencia (el escaneo original)
        ↓
  JSON o MusicXML         ← alturas, ritmos y acordes
        ↓
  scripts/render_tabs.py  ← LilyPond
        ↓
tabs/out/*.pdf            ← pentagrama de bajo + tab de 4 cuerdas
```

## Cómo se usa

```bash
# Ejemplo incluido (Billie's Bounce)
python3 scripts/render_tabs.py tabs/src/billies-bounce.json

# También escribe tab ASCII
python3 scripts/render_tabs.py tabs/src/billies-bounce.json --ascii

# MusicXML exportado desde MuseScore / Audiveris
python3 scripts/render_tabs.py transcripcion.musicxml -o tabs/out/giant-steps
```

Hace falta [LilyPond](https://lilypond.org/) (`sudo apt-get install lilypond`).

## Cómo completar el resto de temas

Para cada PDF de `partituras/` hay tres caminos, de más control a más automático:

1. **JSON a mano** (el del ejemplo). Copia `tabs/src/billies-bounce.json` y escribe compás a compás: `pitch` en notación científica (`A2`, `Db3`, `F#2`) y `dur` al estilo LilyPond (`4` negra, `8` corchea, `4.` negra con puntillo). `pitch: null` es silencio.
2. **MusicXML**. Pasa el PDF por Audiveris o MuseScore, corrige el OMR y exporta `.musicxml`. Este script lo convierte al mismo layout.
3. **Híbrido**. OMR para el esqueleto + corrección de las notas que falle (walking bass cromático, ghost notes, cambios de clave).

La digitación de la tab la elige LilyPond sobre afinación de bajo `E A D G` (la misma que el contrabajo, una octava escrita). El script también puede emitir tab ASCII con posiciones graves (trastes bajos).

El ejemplo de Billie's Bounce toma el **intro** de la transcripción de Curley Russell; los dos choros de blues en Fa son una línea walking tocable sobre los mismos cambios, para mostrar el layout completo.
