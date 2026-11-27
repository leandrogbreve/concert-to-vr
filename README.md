# concert-to-vr

Pipeline pessoal para transformar vídeos de shows em ambientes de realidade virtual no Meta Quest: o palco é reconstruído em 3D a partir dos ângulos do vídeo e você assiste sentado na plateia, na posição da câmera frontal.

Plano completo: https://claude.ai/artifact/AzrpSqfSwFp2nbVu5izC6g

## Como funciona

Nada pesado roda no computador local. O vídeo do show vai para o Google Drive, os notebooks rodam no Google Colab (com GPU) e o app do Quest é compilado pelo GitHub Actions.

| Fase | Notebook | Resultado |
| --- | --- | --- |
| 0 | `notebooks/00_teste_ambiente.ipynb` | Confirma GPU e acesso ao Drive |
| 1 | `notebooks/01_video.ipynb` | Cortes por música + 3D/profundidade (iw3) |
| 2 | `notebooks/02_tomadas.ipynb` | Mapa de tomadas: cortes, câmeras, enquadramento, pessoas |
| 3 | `notebooks/03_palco.ipynb` | Palco 3D reconstruído e texturizado, 360° (`palco.glb`) |
| 4 | `notebooks/04_banda.ipynb` | Músicos no palco (recortes com volume ou corpos 3D) |
| 5 | `notebooks/05_audio.ipynb` | Faixas separadas e posicionadas |
| 6 | `notebooks/06_pacote.ipynb` | Pacote do show para o Quest |

## Estrutura

```
notebooks/   notebooks do Colab, um por fase
scripts/     código Python usado pelos notebooks
shows/       fichas dos shows (show.yaml), uma pasta por show
app/         app "Player de shows" para o Quest (Unity)
```

Os arquivos grandes (vídeos, faixas, cenários) ficam no Google Drive, em `CONCERT-TO-VR/Shows/<show>/`, nunca no repositório.

## Uso

Projeto de uso pessoal. Use apenas vídeos que você tem o direito de usar e não distribua os pacotes gerados.
