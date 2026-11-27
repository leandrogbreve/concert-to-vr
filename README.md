# concert-to-vr

Pipeline pessoal para transformar vídeos de shows em ambientes de realidade virtual no Meta Quest.

Plano completo: https://claude.ai/artifact/AzrpSqfSwFp2nbVu5izC6g

## Como funciona

Nada pesado roda no computador local. O vídeo do show vai para o Google Drive, os notebooks rodam no Google Colab (com GPU) e o app do Quest é compilado pelo GitHub Actions.

| Fase | Notebook | Resultado |
| --- | --- | --- |
| 0 | `notebooks/00_teste_ambiente.ipynb` | Confirma GPU e acesso ao Drive |
| 1 | `notebooks/01_video.ipynb` | Vídeo limpo + versão 3D lado a lado (SBS) |
| 2 | `notebooks/02_audio.ipynb` | Faixas separadas (voz, violões, baixo, bateria, plateia) |
| 3 | `notebooks/03_cenario.ipynb` | Palco em `.glb` + imagens de prévia |
| 4 | `notebooks/04_banda.ipynb` | Recortes dos músicos (opcional) |
| 5 | `notebooks/05_pacote.ipynb` | Pacote do show para o Quest |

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
