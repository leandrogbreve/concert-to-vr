"""
Gera o palco 3D de um show a partir da planta (cameras.yaml) e das placas limpas.

Uso (Blender sem interface, ou Python com o módulo bpy):
    python palco_blender.py --planta cameras.yaml --placas DIR --saida DIR [--render lugar,360] [--amostras 24]

Coordenadas: X = esquerda(-)/direita(+) vista da plateia; Y = para o fundo do palco (+) ou plateia (-);
Z = altura. Origem no centro da borda do palco, no nível do piso da plateia.
Campo de visão (teatro.campo em cameras.yaml): 180 = só a metade da frente é detalhada (padrão,
mais leve); 360 = teatro completo. Saídas em --saida: palco.glb, texturas, vista_lugar.jpg,
panorama_180.jpg (ou panorama_360.jpg).
"""
import argparse
import math
import os
import random
import sys

import bpy
import bmesh
import numpy as np
import yaml
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument('--planta', required=True)
    p.add_argument('--placas', default='')
    p.add_argument('--saida', required=True)
    p.add_argument('--render', default='lugar,panorama')
    p.add_argument('--amostras', type=int, default=24)
    p.add_argument('--largura_panorama', type=int, default=1536)
    p.add_argument('--gpu', action='store_true', help='renderiza na GPU (CUDA/OptiX) se houver')
    return p.parse_args(argv)


A = args()
os.makedirs(A.saida, exist_ok=True)
CFG = yaml.safe_load(open(A.planta, encoding='utf-8'))
PL = CFG['planta']
TEATRO = CFG.get('teatro', {})
PROJ = CFG.get('projecao', {})
random.seed(7)
np.random.seed(7)
import time
_t0 = time.time()


def etapa(msg):
    print(f'[{time.time() - _t0:6.0f}s] {msg}', flush=True)


etapa('Montando a cena')

# ---------------------------------------------------------------- cena limpa
bpy.ops.wm.read_factory_settings(use_empty=True)
cena = bpy.context.scene
cena.unit_settings.system = 'METRIC'


def material(nome, cor, rug=0.8, emissao=None, forca=0.0, imagem=None, uv=None):
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (*cor, 1)
    bsdf.inputs['Roughness'].default_value = rug
    if imagem:
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = imagem
        if uv:
            uvn = nt.nodes.new('ShaderNodeUVMap')
            uvn.uv_map = uv
            nt.links.new(uvn.outputs['UV'], tex.inputs['Vector'])
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    if emissao:
        bsdf.inputs['Emission Color'].default_value = (*emissao, 1)
        bsdf.inputs['Emission Strength'].default_value = forca
    return m


def imagem_ruido(nome, base, var, tam=512, manchas=True):
    """Textura procedural salva em PNG (exporta no glTF)."""
    caminho = os.path.join(A.saida, f'{nome}.png')
    if not os.path.exists(caminho):
        y, x = np.mgrid[0:tam, 0:tam] / tam
        ruido = np.zeros((tam, tam))
        for f in (2, 4, 8, 16, 32):
            fase = np.random.rand(2) * 6.28
            ruido += np.sin(x * f * 6.28 + fase[0] + np.sin(y * f * 3.1)) * np.cos(y * f * 6.28 + fase[1]) / f
        ruido += np.random.rand(tam, tam) * 0.15
        ruido = (ruido - ruido.min()) / (np.ptp(ruido) + 1e-6)
        if manchas:
            ruido = np.where(ruido > 0.62, ruido * 1.25, ruido * 0.85)
        img = np.clip(np.array(base)[None, None, :] + (ruido[..., None] - 0.5) * np.array(var)[None, None, :], 0, 1)
        im = bpy.data.images.new(nome, tam, tam)
        rgba = np.concatenate([img, np.ones((tam, tam, 1))], axis=2)
        im.pixels.foreach_set(rgba[::-1].astype(np.float32).ravel())
        im.filepath_raw = caminho
        im.file_format = 'PNG'
        im.save()
        return im
    return bpy.data.images.load(caminho)


def caixa(nome, centro, tam, mat, colecao=None):
    bpy.ops.mesh.primitive_cube_add(location=centro)
    o = bpy.context.active_object
    o.name = nome
    o.scale = (tam[0] / 2, tam[1] / 2, tam[2] / 2)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    return o


def cilindro(nome, centro, raio, altura, mat, vertices=16):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=raio, depth=altura, location=centro)
    o = bpy.context.active_object
    o.name = nome
    o.data.materials.append(mat)
    return o


def plano_grade(nome, tamanho_x, tamanho_y, cortes_x, cortes_y, local, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=cortes_x, y_subdivisions=cortes_y, size=1, location=local, rotation=rot)
    o = bpy.context.active_object
    o.name = nome
    o.scale = (tamanho_x, tamanho_y, 1)
    bpy.ops.object.transform_apply(scale=True)
    return o


# ---------------------------------------------------------------- medidas
palco = PL['palco']
LARG, PROF, ALT = palco['largura'], palco['profundidade'], palco['altura']
T_LARG = TEATRO.get('largura', 22.0)
T_PROF_PLATEIA = TEATRO.get('profundidade_plateia', 24.0)
T_ALT = TEATRO.get('altura', 14.0)
FUNDO_Y = PROF + TEATRO.get('folga_fundo', 0.5)
CAMPO = int(TEATRO.get('campo', 180))
# Em 180°, o que fica atrás do lugar do usuário não é modelado em detalhe
LIMITE_TRAS = PL['seu_lugar']['z'] - 1.5 if CAMPO == 180 else -T_PROF_PLATEIA

# ---------------------------------------------------------------- materiais
img_parede = imagem_ruido('parede_desgastada', (0.32, 0.17, 0.12), (0.25, 0.14, 0.10))
def imagem_tapete(nome='tapete_circulos', tam=1024, passo=64):
    caminho = os.path.join(A.saida, f'{nome}.png')
    if os.path.exists(caminho):
        return bpy.data.images.load(caminho)
    y, x = np.mgrid[0:tam, 0:tam].astype(np.float32)
    cx, cy = (x % passo) - passo / 2, (y % passo) - passo / 2
    r = np.hypot(cx, cy)
    aneis = ((np.abs(r - passo * 0.32) < 2.2) | (r < 3.0)).astype(np.float32)
    base = np.array([0.03, 0.035, 0.08]); cor = np.array([0.18, 0.24, 0.55])
    img = base[None, None] + aneis[..., None] * (cor - base)[None, None]
    img *= (0.85 + 0.15 * np.random.rand(tam, tam))[..., None]
    im = bpy.data.images.new(nome, tam, tam)
    im.pixels.foreach_set(np.concatenate([img, np.ones((tam, tam, 1))], 2)[::-1].astype(np.float32).ravel())
    im.filepath_raw = caminho; im.file_format = 'PNG'; im.save()
    return im


img_tapete = imagem_tapete()
img_piso = imagem_ruido('piso_plateia', (0.10, 0.07, 0.06), (0.06, 0.04, 0.03), manchas=False)
M_PAREDE = material('parede', (0.3, 0.16, 0.11), imagem=img_parede)
M_TAPETE = material('tapete', (0.05, 0.06, 0.12), rug=0.95, imagem=img_tapete)
M_PISO = material('piso_plateia', (0.1, 0.07, 0.06), imagem=img_piso)
M_PRETO = material('preto_fosco', (0.015, 0.015, 0.018), rug=1.0)
M_COLUNA = material('coluna_vermelha', (0.3, 0.03, 0.03), rug=0.6, emissao=(0.8, 0.06, 0.04), forca=0.35)
M_METAL = material('metal_escuro', (0.16, 0.16, 0.17), rug=0.35)
M_VELA = material('vela', (0.95, 0.92, 0.82), emissao=(1.0, 0.75, 0.4), forca=1.5)
M_CHAMA = material('chama', (1, 0.7, 0.3), emissao=(1.0, 0.6, 0.2), forca=25)
M_LAVA = material('luminaria_lava', (0.8, 0.05, 0.03), emissao=(1.0, 0.08, 0.04), forca=2.5)
M_ASSENTO = material('assento', (0.25, 0.04, 0.04), rug=0.9)
M_PUBLICO = material('publico', (0.03, 0.03, 0.035), rug=1.0)
M_MADEIRA = material('madeira', (0.2, 0.12, 0.07), rug=0.7)
M_PONTO_LUZ = material('ponto_luz', (1, 1, 1), emissao=(0.75, 0.8, 1.0), forca=12)

# ---------------------------------------------------------------- palco
plataforma = caixa('palco_plataforma', (0, PROF / 2, ALT / 2 - 0.01), (LARG, PROF, ALT - 0.02), M_PRETO)
tapete = plano_grade('palco_tapete', LARG, PROF, 48, 30, (0, PROF / 2, ALT))
tapete.data.materials.append(M_TAPETE)
for d in tapete.data.uv_layers.active.data:  # ~1,2 m por repetição do padrão
    d.uv = (d.uv[0] * LARG / 1.2, d.uv[1] * PROF / 1.2)
parede_fundo = plano_grade('palco_fundo', T_LARG, T_ALT, 48, 30, (0, FUNDO_Y, T_ALT / 2), rot=(math.radians(90), 0, 0))
parede_fundo.data.materials.append(M_PAREDE)

# colunas vermelhas e pontos de luz no fundo
n_col = TEATRO.get('colunas_fundo', 4)
for i in range(n_col):
    x = -LARG / 2 + LARG * (i + 0.5) / n_col
    caixa(f'coluna_{i}', (x, FUNDO_Y - 0.15, T_ALT * 0.35), (0.22, 0.15, T_ALT * 0.7), M_COLUNA)
M_BOLHA = material('bolha_luz', (0.3, 0.35, 0.6), emissao=(0.35, 0.45, 1.0), forca=0.9)
for i in range(TEATRO.get('bolhas_fundo', 14)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=random.uniform(0.15, 0.35),
                                         location=(random.uniform(-LARG / 2, LARG / 2), FUNDO_Y - 0.3, random.uniform(ALT + 2.0, T_ALT * 0.55)))
    bpy.context.active_object.data.materials.append(M_BOLHA)
    bpy.context.active_object.name = f'bolha_{i}'
for i in range(60):
    x = random.uniform(-LARG / 2, LARG / 2)
    z = random.uniform(ALT + 1.5, T_ALT * 0.65)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=4, radius=0.035, location=(x, FUNDO_Y - 0.05, z))
    bpy.context.active_object.data.materials.append(M_PONTO_LUZ)
    bpy.context.active_object.name = f'ponto_luz_{i}'

# praticável da bateria
mus = PL.get('musicos', {})
if 'bateria' in mus and mus['bateria'].get('praticavel'):
    b = mus['bateria']
    h = b['praticavel']
    caixa('praticavel_bateria', (b['x'], b['z'], ALT + h / 2), (2.6, 2.2, h), M_PRETO)

# marcadores dos músicos (o app substitui pelos músicos da Fase 4)
for nome, m in mus.items():
    base = ALT + (m.get('praticavel') or 0)
    vazio = bpy.data.objects.new(f'musico_{nome}', None)
    vazio.location = (m['x'], m['z'], base)
    vazio.empty_display_type = 'PLAIN_AXES'
    cena.collection.objects.link(vazio)
    if m.get('sentado', True) and nome != 'bateria':
        # banquinho: assento redondo + coluna fina
        cilindro(f'banco_assento_{nome}', (m['x'], m['z'] + 0.25, base + 0.68), 0.19, 0.05, M_METAL)
        cilindro(f'banco_coluna_{nome}', (m['x'], m['z'] + 0.25, base + 0.34), 0.025, 0.68, M_METAL, 8)
    if nome != 'bateria':
        # estante de partitura à frente do músico
        cilindro(f'estante_{nome}', (m['x'] + 0.1, m['z'] - 0.55, base + 0.55), 0.012, 1.1, M_METAL, 8)
        caixa(f'estante_topo_{nome}', (m['x'] + 0.1, m['z'] - 0.58, base + 0.98), (0.36, 0.012, 0.24), M_PRETO)

# luminárias de lava (uma ou várias)
obj = PL.get('objetos', {})
lavas = obj.get('luminarias_lava') or ([obj['luminaria_lava_vermelha']] if isinstance(obj.get('luminaria_lava_vermelha'), dict) else [])
for i, l in enumerate(lavas):
    cilindro(f'luminaria_base_{i}', (l['x'], l['z'], ALT + 0.15), 0.12, 0.3, M_METAL)
    cilindro(f'luminaria_lava_{i}', (l['x'], l['z'], ALT + 0.55), 0.1, 0.5, M_LAVA)
    bpy.ops.object.light_add(type='POINT', location=(l['x'], l['z'], ALT + 0.6))
    luz = bpy.context.active_object
    luz.data.color = (1, 0.1, 0.05)
    luz.data.energy = 30
    luz.name = f'luz_lava_{i}'

# velas e candelabros
velas = []
for i in range(TEATRO.get('velas_piso', 26)):
    x = random.uniform(-LARG / 2 + 0.4, LARG / 2 - 0.4)
    y = random.uniform(0.3, PROF - 0.6)
    perto = any((x - m['x']) ** 2 + (y - m['z']) ** 2 < 0.7 for m in mus.values())
    if perto:
        continue
    h = random.choice([0.15, 0.25, 0.35])
    velas.append((x, y, ALT, h))
for i in range(TEATRO.get('candelabros', 7)):
    x = -LARG / 2 + 0.8 + (LARG - 1.6) * i / max(1, TEATRO.get('candelabros', 7) - 1)
    y = PROF - random.uniform(0.3, 1.2)
    alt = random.uniform(1.0, 2.2)
    cilindro(f'candelabro_{i}', (x, y, ALT + alt / 2), 0.025, alt, M_METAL, 8)
    velas.append((x, y, ALT + alt, 0.3))
for i, (x, y, z, h) in enumerate(velas):
    cilindro(f'vela_{i}', (x, y, z + h / 2), 0.05, h, M_VELA, 12)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.018, location=(x, y, z + h + 0.03))
    bpy.context.active_object.data.materials.append(M_CHAMA)
    bpy.context.active_object.name = f'chama_{i}'
# poucas luzes reais (o resto é só emissão), para não pesar no Quest
for i, (x, y, z, h) in enumerate(velas[::3][:10]):
    bpy.ops.object.light_add(type='POINT', location=(x, y, z + h + 0.1))
    luz = bpy.context.active_object
    luz.data.color = (1.0, 0.62, 0.3)
    luz.data.energy = 6
    luz.data.shadow_soft_size = 0.05
    luz.name = f'luz_vela_{i}'

# luz geral azul do show
for i, x in enumerate((-4, 0, 4)):
    bpy.ops.object.light_add(type='SPOT', location=(x, PROF / 2 - 1, T_ALT - 1))
    luz = bpy.context.active_object
    luz.data.color = (0.35, 0.45, 1.0)
    luz.data.energy = 900
    luz.data.spot_size = math.radians(55)
    luz.data.spot_blend = 0.6
    luz.name = f'luz_azul_{i}'
    luz.rotation_euler = (0, 0, 0)

# ---------------------------------------------------------------- teatro
# Em 180° a plateia vai só até um pouco atrás do usuário; atrás disso fica um fundo escuro.
tras = max(LIMITE_TRAS, -T_PROF_PLATEIA)
prof_casa = -tras
piso = plano_grade('plateia_piso', T_LARG, prof_casa, 4, 4, (0, tras / 2, 0))
piso.data.materials.append(M_PISO)
for lado in (-1, 1):
    comp = prof_casa + FUNDO_Y
    p = plano_grade(f'parede_lateral_{"esq" if lado < 0 else "dir"}', comp, T_ALT, 8, 8,
                    (lado * T_LARG / 2, (FUNDO_Y + tras) / 2, T_ALT / 2), rot=(math.radians(90), 0, math.radians(90)))
    p.data.materials.append(M_PAREDE)
    n_pil = max(2, int(comp // 5))
    for k in range(n_pil):
        y = tras + 1 + k * (comp - 2) / (n_pil - 1)
        caixa(f'pilastra_{lado}_{k}', (lado * (T_LARG / 2 - 0.2), y, T_ALT / 2), (0.4, 0.6, T_ALT), M_PAREDE)
fundo_plateia = plano_grade('parede_fundo_plateia', T_LARG, T_ALT, 2, 2, (0, tras, T_ALT / 2), rot=(math.radians(90), 0, 0))
fundo_plateia.data.materials.append(M_PRETO if CAMPO == 180 else M_PAREDE)
teto = plano_grade('teto', T_LARG, prof_casa + FUNDO_Y, 4, 4, (0, (FUNDO_Y + tras) / 2, T_ALT), rot=(math.radians(180), 0, 0))
teto.data.materials.append(M_PAREDE)

bal = TEATRO.get('balcao')
if bal and CAMPO == 360:
    caixa('balcao_laje', (0, -T_PROF_PLATEIA + bal['profundidade'] / 2, bal['altura']), (T_LARG, bal['profundidade'], 0.4), M_PAREDE)
    caixa('balcao_guarda', (0, -T_PROF_PLATEIA + bal['profundidade'], bal['altura'] + 0.55), (T_LARG, 0.15, 0.9), M_COLUNA)

# assentos e público (silhuetas); o lugar do usuário e os vizinhos imediatos ficam livres
lugar = PL['seu_lugar']
fila0 = TEATRO.get('primeira_fila_y', lugar['z'])
corredor = TEATRO.get('corredor_x', [-0.6, 0.6])
for f in range(TEATRO.get('filas', 16)):
    y = fila0 - f * 1.0
    if y < tras + 0.5:
        break
    x = -T_LARG / 2 + 1.0
    while x < T_LARG / 2 - 1.0:
        livre = abs(x - lugar['x']) < 0.9 and abs(y - lugar['z']) < 0.5
        if not (corredor[0] < x < corredor[1]) and not livre:
            caixa(f'assento_{f}_{x:.1f}', (x, y - 0.25, 0.45), (0.5, 0.5, 0.9), M_ASSENTO)
            if random.random() < TEATRO.get('ocupacao', 0.85):
                cilindro(f'pessoa_{f}_{x:.1f}', (x, y - 0.15, 0.95), 0.2, 0.6, M_PUBLICO, 8)
                bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.11, location=(x, y - 0.12, 1.38))
                bpy.context.active_object.data.materials.append(M_PUBLICO)
        x += 0.55
# público sentado no chão à frente do palco, como nas tomadas da C04 (opcional)
for i in range(TEATRO.get('publico_frente', 0)):
    x = random.uniform(-LARG / 2, LARG / 2)
    y = random.uniform(lugar['z'] + 0.8, -0.4)
    if abs(x - lugar['x']) < 1.2:
        continue
    cilindro(f'frente_{i}', (x, y, 0.35), 0.2, 0.7, M_PUBLICO, 8)

# ---------------------------------------------------------------- câmera do lugar e projeção das placas
def camera(nome, pos, alvo, fov_h_graus, largura=1920, altura=1080):
    dados = bpy.data.cameras.new(nome)
    dados.sensor_fit = 'HORIZONTAL'
    dados.angle = math.radians(fov_h_graus)
    obj = bpy.data.objects.new(nome, dados)
    cena.collection.objects.link(obj)
    obj.location = pos
    direcao = Vector(alvo) - Vector(pos)
    obj.rotation_euler = direcao.to_track_quat('-Z', 'Y').to_euler()
    bpy.context.view_layer.update()
    return obj


cam_lugar = camera('camera_lugar', (lugar['x'], lugar['z'], lugar['altura_olhos']),
                   (lugar['x'], PROF / 2, ALT + 1.0), PROJ.get('fov_lugar', 70))


def projetar(obj, cam, img, largura, altura, nome_mat):
    """UVs a partir da câmera de projeção; faces dentro do quadro recebem a placa."""
    cena.render.resolution_x, cena.render.resolution_y = largura, altura
    bpy.context.view_layer.update()
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    uv = bm.loops.layers.uv.get('proj') or bm.loops.layers.uv.new('proj')
    mw = obj.matrix_world
    mat_proj = material(nome_mat, (1, 1, 1), rug=0.9, imagem=img, uv='proj')
    me.materials.append(mat_proj)
    idx = len(me.materials) - 1
    dentro = 0
    for f in bm.faces:
        ok = True
        for lp in f.loops:
            c = world_to_camera_view(cena, cam, mw @ lp.vert.co)
            lp[uv].uv = (c.x, c.y)
            if not (0 <= c.x <= 1 and 0 <= c.y <= 1 and c.z > 0):
                ok = False
        if ok:
            f.material_index = idx
            dentro += 1
    bm.to_mesh(me)
    bm.free()
    # glTF usa o primeiro UV para texturas sem mapeamento explícito: garante um UV base também
    if 'UVMap' not in me.uv_layers:
        me.uv_layers.new(name='UVMap')
    return dentro


for k, pj in enumerate(PROJ.get('placas', [])):
    caminho = os.path.join(A.placas, pj['arquivo'])
    if not os.path.exists(caminho):
        print('Placa não encontrada, pulando:', caminho)
        continue
    img = bpy.data.images.load(caminho)
    w, h = img.size
    cam = camera(f'proj_{k}', pj['pos'], pj['alvo'], pj['fov_h'], w, h)
    for alvo in pj.get('superficies', ['palco_tapete', 'palco_fundo']):
        o = bpy.data.objects.get(alvo)
        if o:
            n = projetar(o, cam, img, w, h, f'proj_{k}_{alvo}')
            print(f'Projeção {pj["arquivo"]} em {alvo}: {n} faces')

# ---------------------------------------------------------------- exportar
etapa('Exportando palco.glb')
caminho_glb = os.path.join(A.saida, 'palco.glb')
bpy.ops.export_scene.gltf(filepath=caminho_glb, export_format='GLB', export_lights=True, export_cameras=True,
                          export_yup=True, export_apply=True)
print('Exportado:', caminho_glb)

# ---------------------------------------------------------------- renders de prévia
cena.render.engine = 'CYCLES'
cena.cycles.device = 'CPU'
if A.gpu:
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for tipo in ('OPTIX', 'CUDA'):
            try:
                prefs.compute_device_type = tipo
            except TypeError:
                continue
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type == tipo]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type == tipo
                cena.cycles.device = 'GPU'
                etapa(f'Render na GPU ({tipo}: {gpus[0].name})')
                break
    except Exception as e:
        etapa(f'GPU indisponível, render na CPU ({e})')
if cena.cycles.device == 'CPU':
    etapa('Render na CPU (mais lento)')
cena.cycles.samples = A.amostras
cena.cycles.use_denoising = True
cena.view_settings.view_transform = 'Standard'
cena.view_settings.exposure = TEATRO.get('exposicao', 1.0)
cena.render.image_settings.file_format = 'JPEG'
cena.render.image_settings.quality = 88
mundo = bpy.data.worlds.new('mundo')
mundo.color = (0.002, 0.002, 0.003)
cena.world = mundo
renders = [r.strip() for r in A.render.split(',') if r.strip()]
if 'lugar' in renders:
    cena.camera = cam_lugar
    cena.render.resolution_x, cena.render.resolution_y = 1280, 720
    cena.render.filepath = os.path.join(A.saida, 'vista_lugar.jpg')
    etapa(f'Renderizando a vista do seu lugar ({A.amostras} amostras)')
    bpy.ops.render.render(write_still=True)
    print('Render:', cena.render.filepath)
if 'panorama' in renders:
    pano = camera('camera_panorama', cam_lugar.location[:], (lugar['x'], PROF / 2, lugar['altura_olhos']), 90)
    pano.data.type = 'PANO'
    pano.data.panorama_type = 'EQUIRECTANGULAR'
    if CAMPO == 180:
        pano.data.longitude_min, pano.data.longitude_max = math.radians(-90), math.radians(90)
        cena.render.resolution_x, cena.render.resolution_y = A.largura_panorama, A.largura_panorama
    else:
        cena.render.resolution_x, cena.render.resolution_y = A.largura_panorama, A.largura_panorama // 2
    cena.camera = pano
    cena.render.filepath = os.path.join(A.saida, f'panorama_{CAMPO}.jpg')
    etapa(f'Renderizando o panorama {CAMPO}° ({cena.render.resolution_x}x{cena.render.resolution_y})')
    bpy.ops.render.render(write_still=True)
    print('Render:', cena.render.filepath)

etapa('Pronto')
# o módulo bpy às vezes falha ao fechar o Python (falha de segmentação depois de tudo salvo); saímos direto
sys.stdout.flush()
os._exit(0)
