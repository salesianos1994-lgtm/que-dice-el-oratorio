# Reel «¡Es hoy!» — Campamento de las CAS 2026

Reel vertical (1080×1920, 30 fps, ~14,9 s) en motion graphics con la estética del meme viral
«¡Es hoy, es hoy!»: tipografía tipo sticker (Anton, contorno azul marino, sombra roja),
golpes de cámara, destellos y confeti, con los colores del logo del Colegio Oratorio Don Bosco.

Descripción fija en la parte inferior del video (dentro de la zona segura de Instagram):

> **COMIENZA HOY EL CAMPAMENTO DE LAS CAS**
> Una instancia de encuentro con 16 centros de las Comunidades Apostólicas Salesianas de todo el país.
> **Del jueves 17 al domingo 20 de diciembre.**

## Escenas

| Tiempo | Escena |
|---|---|
| 0,0–2,5 s | Apertura «¡ES HOY!» (o el clip del meme, si se entrega con `--clip`) |
| 2,5–4,8 s | «COMIENZA HOY» |
| 5,0–7,4 s | Carpa y fogata + «CAMPAMENTO DE LAS CAS» |
| 7,5–9,9 s | «DICIEMBRE 2026»: línea de tiempo jue 17 (COMIENZA) → dom 20 (FINALIZA) |
| 10,1–12,4 s | Contador 1 → 16 «CENTROS DE TODO EL PAÍS» con 16 carpas |
| 12,5–14,9 s | Logo + «¡ES HOY! ¡QUE COMIENCE EL CAMPAMENTO!» |

## Cómo se genera

Requisitos: Python 3, Pillow, numpy, ffmpeg. Fuentes OFL de Google Fonts (Anton, Montserrat).

```bash
# Versión sin audio, con apertura tipográfica
python3 render_eshoy.py --fonts FUENTES/ --logo logo_oratorio.png \
  --out salida/REEL_es_hoy_campamento_CAS_v1.mp4

# Versión con el clip del meme al inicio (solo el tramo «es hoy, es hoy»).
# Se usa también el audio del clip.
python3 render_eshoy.py --fonts FUENTES/ --logo logo_oratorio.png \
  --clip es_hoy.mp4 --clip-start 0.0 --clip-end 2.4 \
  --out salida/REEL_es_hoy_campamento_CAS_v2_clip.mp4

# Fotogramas de prueba
python3 render_eshoy.py ... --preview 0.5,3.3,8.4,13.3 --preview-dir /tmp/prev
```

## Lo que no se versiona

El repositorio es público: videos, imágenes, logo y salidas quedan fuera (`.gitignore`).
