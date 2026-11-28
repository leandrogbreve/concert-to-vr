# Instruções para agentes (Gemini/Antigravity, Claude)

Projeto pessoal: transformar o vídeo de um show num ambiente 3D (180°) para assistir sentado na plateia.
Leia o README.md para o fluxo completo. Responda e comente em português do Brasil.

## Divisão do trabalho
- **Colab (GPU):** notebooks em `notebooks/` (tomadas, placas limpas, banda, áudio, pacote).
- **PC local (Windows, sem GPU forte):** ajustes do palco no Blender, conferência de imagens, edição de YAML.
- **Claude:** escreve e corrige código, decide a planta e revisa marcos. Para economizar, mande a ele só resumos e imagens pequenas.

## Laço de ajuste do palco (pode rodar no PC local)
Objetivo: a vista renderizada do lugar do usuário (`vista_lugar.jpg`) deve bater com o quadro da câmera frontal (`referencia_lugar` em `cameras.yaml`, ex.: T0260).

1. Edite só `shows/<show>/cameras.yaml` (planta: posições em metros; teatro; projecao).
2. Rode (ajuste os caminhos do Blender e do Google Drive):
   ```
   "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe" -b -P scripts/palco_blender.py -- ^
     --planta shows/<show>/cameras.yaml ^
     --placas "G:\Meu Drive\CONCERT-TO-VR\Shows\<show>\03_palco\placas_v2" ^
     --saida saida_local --render lugar --amostras 8
   ```
   Uma vez só, antes: `"C:\Program Files\Blender Foundation\Blender 4.2\4.2\python\bin\python.exe" -m pip install pyyaml`
3. Compare `saida_local/vista_lugar.jpg` com o quadro de referência (lado a lado). Corrija em `cameras.yaml`:
   - músicos/objetos no lugar errado → `planta.musicos` / `planta.objetos` (x: esquerda−/direita+; z: profundidade a partir da borda do palco);
   - palco grande/pequeno demais ou visto de cima/de baixo → `planta.palco.altura`, `planta.seu_lugar` (z mais negativo = mais longe; altura_olhos);
   - enquadramento → `projecao.fov_lugar`.
4. Repita até bater. Registre cada mudança num commit curto. Não altere `scripts/palco_blender.py` sem necessidade.

## Regras
- Uso pessoal: não publicar vídeos, áudios, pacotes ou imagens do show.
- Pessoas são referidas pela função (vocal, guitarra principal, baixo, guitarra 2, bateria), não por reconhecimento de rosto.
- Arquivos grandes ficam no Google Drive (`CONCERT-TO-VR/`), nunca no repositório.
