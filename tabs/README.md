# Tabs

Partitura de bajo **arriba** y tablatura de 4 cuerdas **abajo**, alineadas por compás.

Los PDF de `partituras/` son escaneos. Este generador no lee la foto: graba un score estructurado (JSON o MusicXML) como un fake book de jazz.

```
partituras/*.pdf     referencia
        ↓
  JSON / MusicXML    notas, ritmos, acordes
        ↓
  scripts/render_tabs.py
        ↓
tabs/out/*.pdf       ChordNames + pentagrama + TAB
tabs/out/*.midi      para oír la línea
```

Ejemplo (Billie's Bounce, 2 páginas):

![Página 1](out/billies-bounce-page1.png)

## Cómo se usa

```bash
python3 scripts/render_tabs.py tabs/src/billies-bounce.json --ascii
python3 scripts/render_tabs.py transcripcion.musicxml -o tabs/out/giant-steps
```

Hace falta [LilyPond](https://lilypond.org/) 2.24+.

El grabado pone 4 compases por sistema, acordes de jazz encima, marcas de sección, ghost notes (`x`) y digitación de walking (cuerdas al aire y trastes 0–7 cuando se puede). La tab no elige el traste 12 si hay una posición grave.

## Cómo completar el resto de temas

1. **JSON** — copia `tabs/src/billies-bounce.json`. `pitch` en notación científica (`A2`, `Db3`), `dur` al estilo LilyPond (`4`, `8`, `4.`), `ghost: true` para ahogadas.
2. **MusicXML** — Audiveris o MuseScore sobre el PDF, se corrige el OMR y se pasa al script.
3. **Híbrido** — OMR para el esqueleto + corrección del walking cromático.

El intro del ejemplo sigue la transcripción de Curley Russell; los dos choros son una línea walking sobre el blues en Fa, en primera/segunda posición.
