# concert-to-vr

Pipeline pessoal para transformar vídeos de shows em ambientes de realidade virtual no Meta Quest: o palco é reconstruído em 3D a partir dos ângulos do vídeo e você assiste sentado na plateia, na posição da câmera frontal.

Plano completo: https://claude.ai/artifact/AzrpSqfSwFp2nbVu5izC6g

## Como funciona

Nada pesado roda no computador local. O vídeo do show vai para o Google Drive, os notebooks rodam no Google Colab (com GPU) e o app do Quest é compilado pelo GitHub Actions.

| Fase | Notebook | Resultado |
| --- | --- | --- |
| 0 | `notebooks/00_teste_ambiente.ipynb` | Confirma GPU, Drive e analisa o vídeo de origem |
| 1 | (sem notebook) | Vídeo em `00_rip/` + ficha `show.yaml` com setlist e tempos |
| 2 | `notebooks/02_tomadas.ipynb` | Mapa de tomadas: cortes, câmeras, enquadramento, pessoas |
| 3 | `notebooks/03_palco.ipynb` | Placas limpas, reconstrução (VGGT), palco 3D 180° (`palco.glb`) e prévias |
| 4 | `notebooks/04_banda.ipynb` | Músicos: recortes com transparência e profundidade (SAM 2) + poses |
| 5 | `notebooks/05_audio.ipynb` | Faixas separadas (Demucs) e posições no palco |
| 6 | `notebooks/06_pacote.ipynb` | Pacote `.zip` do show para o player |

## Como testar

- **No Colab:** o `03_palco` mostra a vista do seu lugar ao lado do quadro original e um visualizador 180° (arraste para olhar em volta).
- **Celular, notebook ou Quest:** abra o player web (página publicada pelo Claude), toque em *Abrir pacote* e escolha o `.zip` gerado pelo `06_pacote`. No celular, mova o aparelho ou arraste; use fones. No Quest, *Entrar em VR*.

## Estrutura

```
notebooks/   notebooks do Colab, um por fase
scripts/     scripts usados pelos notebooks (ex.: palco_blender.py)
shows/       fichas dos shows (show.yaml), uma pasta por show
player/      player web (WebXR) que abre o pacote no celular, no notebook e no Quest
```

Os arquivos grandes (vídeos, faixas, cenários) ficam no Google Drive, em `CONCERT-TO-VR/Shows/<show>/`, nunca no repositório.

## Uso

Projeto de uso pessoal. Use apenas vídeos que você tem o direito de usar e não distribua os pacotes gerados.
