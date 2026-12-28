# Calibración de color de un LED RGB con una LDR

Herramientas para **medir cuánta luz da realmente cada color** de un LED RGB y
corregir la mezcla para que el brillo percibido sea parejo. Nacieron para
ajustar el visualizador de audio `PotenciaRapidaRGB_FFT` del repositorio
*audio-inmp441*.

Una LDR común (CdS, p. ej. GL5528) tiene una sensibilidad espectral parecida a
la del ojo humano (pico cerca de 540 nm). No da lux calibrados, pero sirve para
**comparar los tres canales del mismo LED**.

## Herramientas

| Carpeta | Qué hace |
|---|---|
| [`CalibracionPercepcionRGB`](CalibracionPercepcionRGB) | Enciende R, G y B a fondo por turnos, mide cada uno con la LDR y calcula los pesos `PERCEP_WEIGHT_R/G/B` listos para pegar en el sketch principal. |
| [`BarridoRGB_LDR`](BarridoRGB_LDR) | Recorre una grilla de combinaciones R/G/B (6³ = 216 por defecto, ~35 s) e imprime `R,G,B,LDR` por serial. |

En `BarridoRGB_LDR` también están los scripts de Python que capturan y
analizan los datos:

| Script | Uso |
|---|---|
| `barrido_rgb_ldr.py` | Lee el puerto serie y guarda un CSV con el barrido |
| `ajustar_ecuaciones.py` | Ajusta ecuaciones de brillo a partir del CSV |
| `ajustar_color_por_potencia.py` | Genera el mapa de color según potencia |

Los `.csv`, `.png` y `.log` son mediciones reales de julio de 2026.

![Ajuste de ecuaciones](BarridoRGB_LDR/ecuaciones_ajuste.png)

## Montaje

```
LDR (divisor de tensión):
  3.3V ── LDR ── GPIO34 ── 10 kΩ ── GND

LED RGB de ánodo común (ánodo a 3.3V):
  R → GPIO26    G → GPIO27    B → GPIO14
```

Pon la LDR pegada al LED (idealmente dentro de un tubo o pajilla para tapar la
luz ambiente), no la muevas entre mediciones y evita cambios de luz en la
habitación.

## Uso

1. Carga el sketch y abre el Monitor Serie a 115200.
2. Para el barrido, cierra el monitor y ejecuta
   `python barrido_rgb_ldr.py` hasta que aparezca `END`.
