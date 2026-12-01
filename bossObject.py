import os
import math
import numpy as np
from PIL import Image, ImageDraw
from OpenGL.GL import *
from texture import Texture, pixelArt
from inimigoObject import retangulosEncostam
from textoObject import carregarFonte

PASTA_BASE = os.path.dirname(os.path.abspath(__file__))
PASTA_BOSS = os.path.join(PASTA_BASE, 'textures', 'boss_flavio')

# ---- Projétil: Livro Giratório da Constituição ----
TAMANHO_LIVRO = 20          # tamanho visual no mundo (px)
HITBOX_LIVRO = 15           # caixa de colisão um pouco mais justa que o desenho
NUM_ROTACOES_LIVRO = 8      # 8 ângulos (a cada 45 graus) para girar suavemente
TICKS_GIRO_LIVRO = 3        # troca de ângulo a cada 3 updates (~20 quadros/s)
TEMPO_VIDA_LIVRO = 240      # some depois de 4 s por segurança

class LivroConstituicaoObject:
    # Livro da Constituição arremessado pelo boss, girando no ar.
    # (x, y) é o canto inferior esquerdo da caixa de colisão, em pixels do mundo
    texturas = []

    def __init__(self, x, y, vx, vy=0.0, gravidade=0.0):
        self.largura = HITBOX_LIVRO
        self.altura = HITBOX_LIVRO
        self.x = float(x - self.largura / 2)
        self.y = float(y - self.altura / 2)
        self.xAnterior, self.yAnterior = self.x, self.y
        self.vx = float(vx)
        self.vy = float(vy)
        self.gravidade = float(gravidade)
        self.tempoVida = 0
        self.vivo = True

    @classmethod
    def carregarTexturas(cls):
        if cls.texturas:
            return
        caminho = os.path.join(PASTA_BOSS, 'livro_constituicao.png')
        base = Image.open(caminho).convert('RGBA')
        # reduz primeiro para 2x a resolução no mundo para manter a pixel art bem nítida
        base = pixelArt(base, (TAMANHO_LIVRO * 2, TAMANHO_LIVRO * 2))
        cls.texturas = []
        for i in range(NUM_ROTACOES_LIVRO):
            angulo = -i * (360.0 / NUM_ROTACOES_LIVRO)
            rot = base.rotate(angulo, resample=Image.NEAREST, expand=False)
            cls.texturas.append(Texture(rot).texId)

    @classmethod
    def deletarTexturas(cls):
        if cls.texturas:
            glDeleteTextures(cls.texturas)
            cls.texturas = []

    def retangulo(self):
        return (self.x, self.y, self.x + self.largura, self.y + self.altura)

    def atualizar(self, fase, areaVisivel):
        self.xAnterior, self.yAnterior = self.x, self.y
        self.tempoVida += 1
        if self.tempoVida > TEMPO_VIDA_LIVRO:
            self.vivo = False
            return

        self.vy -= self.gravidade
        self.x += self.vx
        self.y += self.vy

        # some se sair longe da área visível ou cair fora do mapa
        esquerda, direita = areaVisivel
        if self.x + self.largura < esquerda - 80 or self.x > direita + 80 or self.y < -40 or self.y > fase.altura + 80:
            self.vivo = False

    def draw(self, sprites, alfa, alinhar):
        if not self.vivo or not self.texturas:
            return
        x = alinhar(self.xAnterior + (self.x - self.xAnterior) * alfa)
        y = alinhar(self.yAnterior + (self.y - self.yAnterior) * alfa)
        dx = (self.largura - TAMANHO_LIVRO) / 2
        dy = (self.altura - TAMANHO_LIVRO) / 2
        frame = (self.tempoVida // TICKS_GIRO_LIVRO) % len(self.texturas)
        if self.vx < 0:
            frame = (len(self.texturas) - frame) % len(self.texturas)
        sprites.desenhar(self.texturas[frame], alinhar(x + dx), alinhar(y + dy), TAMANHO_LIVRO, TAMANHO_LIVRO)


# ---- Boss: Flávio Bolsonaro ----
# Alto (~92 px de altura no mundo, quase o dobro dos 50 px do Lula!)
ALTURA_SPRITE_BOSS = 92
LARGURA_SPRITE_BOSS = round(ALTURA_SPRITE_BOSS * 408 / 475)   # 79 px, mantendo proporção exata
LARGURA_HITBOX_BOSS = 34
ALTURA_HITBOX_BOSS = 86

VIDA_MAX_BOSS = 10
DISTANCIA_ATIVAR_BOSS = 460
VELOCIDADE_BOSS = 1.35
VELOCIDADE_BOSS_FURIA = 1.95
TEMPO_INVENCIVEL_BOSS = 28      # ~0,45 s piscando após levar dano
TEMPO_POSE_ATAQUE = 24          # mantém o braço estendido ao lançar o livro


class BossObject:
    # Boss alto da fase final: patrulha a arena e arremessa Livros Giratórios da Constituição.
    # (x, y) é o canto inferior esquerdo da caixa de colisão, em pixels do mundo
    texturas = {}
    texBarraFundo = 0
    texBarraVida = 0
    texBarraFuria = 0
    texTitulo = 0
    larguraTitulo = 0
    alturaTitulo = 0

    def __init__(self, x, y, largura, altura):
        self.largura = LARGURA_HITBOX_BOSS
        self.altura = ALTURA_HITBOX_BOSS
        self.x = float(x + (largura - self.largura) / 2)
        self.y = float(y)
        self.xAnterior, self.yAnterior = self.x, self.y

        # limites da arena ao redor do spawn (fica sob as plataformas altas, sem bater nos degraus)
        self.limiteEsq = max(40.0, self.x - 360.0)
        self.limiteDir = self.x + 100.0

        self.direcao = -1           # começa olhando para a esquerda (de onde o Lula chega)
        self.direcaoAndar = -1
        self.vy = 0.0
        self.gravidade = 0.5
        self.velQuedaMax = 10.0

        self.vidaMax = VIDA_MAX_BOSS
        self.vida = VIDA_MAX_BOSS
        self.vivo = True
        self.ativo = False

        self.contadorInvencivel = 0
        self.contadorAtaque = 70    # espera ~1 s ao ativar antes do primeiro livro
        self.contadorPoseAtaque = 0
        self.contadorAtaquesFeitos = 0
        self.contadorFrames = 0
        self.frameAndar = 0
        self.contadorExplosao = 0   # partículas de derrota ao morrer

    @classmethod
    def carregarTexturas(cls):
        if cls.texturas:
            return
        res = (LARGURA_SPRITE_BOSS * 2, ALTURA_SPRITE_BOSS * 2)
        def carregar(nome):
            img = Image.open(os.path.join(PASTA_BOSS, nome)).convert('RGBA')
            return Texture(pixelArt(img, res)).texId

        cls.texturas = {
            'esquerda': {
                'idle': carregar('idle_left.png'),
                'walk_01': carregar('walk_01_left.png'),
                'walk_02': carregar('walk_02_left.png'),
                'attack': carregar('attack_left.png'),
            },
            'direita': {
                'idle': carregar('idle_right.png'),
                'walk_01': carregar('walk_01_right.png'),
                'walk_02': carregar('walk_02_right.png'),
                'attack': carregar('attack_right.png'),
            },
        }

        # Texturas da barra de vida do HUD
        cls.texBarraFundo = Texture(Image.new('RGBA', (1, 1), (18, 18, 28, 225))).texId
        cls.texBarraVida = Texture(Image.new('RGBA', (1, 1), (220, 46, 36, 255))).texId
        cls.texBarraFuria = Texture(Image.new('RGBA', (1, 1), (245, 165, 24, 255))).texId

        fonte = carregarFonte(22)
        texto = 'BOSS: FLAVIO BOLSONARO'
        borda = 2
        esq, topo, dir_, baixo = fonte.getbbox(texto, stroke_width=borda)
        margem = 3
        cls.larguraTitulo = dir_ - esq + 2 * margem
        cls.alturaTitulo = baixo - topo + 2 * margem
        img = Image.new('RGBA', (cls.larguraTitulo, cls.alturaTitulo), (0, 0, 0, 0))
        ImageDraw.Draw(img).text(
            (margem - esq, margem - topo), texto, font=fonte,
            fill=(255, 232, 92, 255), stroke_width=borda, stroke_fill=(0, 0, 0, 255)
        )
        cls.texTitulo = Texture(img).texId

    @classmethod
    def deletarTexturas(cls):
        ids = []
        for porEstado in cls.texturas.values():
            ids.extend(porEstado.values())
        for tid in (cls.texBarraFundo, cls.texBarraVida, cls.texBarraFuria, cls.texTitulo):
            if tid:
                ids.append(tid)
        if ids:
            glDeleteTextures(ids)
        cls.texturas = {}
        cls.texBarraFundo = cls.texBarraVida = cls.texBarraFuria = cls.texTitulo = 0

    def retangulo(self, x=None, y=None):
        x = self.x if x is None else x
        y = self.y if y is None else y
        return (x, y, x + self.largura, y + self.altura)

    def topo(self):
        return self.y + self.altura

    def emFuria(self):
        return self.vida <= self.vidaMax // 2

    def levarDano(self, dano, particulas):
        if not self.vivo or not self.ativo or self.contadorInvencivel > 0:
            return False
        self.vida = max(0, self.vida - dano)
        self.contadorInvencivel = TEMPO_INVENCIVEL_BOSS
        particulas.explodir(self.x, self.y + self.altura * 0.4, self.largura, self.altura * 0.5, paleta='fogo')
        if self.vida <= 0:
            self.vivo = False
            self.contadorExplosao = 36
            particulas.explodir(self.x, self.y, self.largura, self.altura, paleta='fogo')
        return True

    def lancarLivros(self, lula, livros):
        # olha na direção do Lula e arremessa 1 ou 2 livros giratórios da Constituição
        cxBoss = self.x + self.largura / 2
        self.direcao = -1 if lula.x < cxBoss else 1

        maoX = cxBoss + self.direcao * 26
        maoY = self.y + self.altura * 0.62

        # mira na altura atual do Lula (para pressionar quem fica parado nas plataformas altas)
        alvoX = lula.x
        alvoY = lula.y + lula.hitAlt * 0.55
        dx = alvoX - maoX
        dy = alvoY - maoY
        dist = max(1.0, math.hypot(dx, dy))

        vel = 3.5 if self.emFuria() else 2.9
        vxBase = (dx / dist) * vel
        vyBase = (dy / dist) * vel
        # garante velocidade horizontal mínima para o livro sempre avançar
        if abs(vxBase) < 1.8:
            vxBase = 1.8 * self.direcao

        self.contadorAtaquesFeitos += 1
        ataqueDuplo = self.emFuria() or (self.contadorAtaquesFeitos % 2 == 0)

        if ataqueDuplo:
            # leque com 2 livros giratórios (um mais alto e um mais baixo)
            livros.append(LivroConstituicaoObject(maoX, maoY, vxBase, vyBase + 0.95, gravidade=0.022))
            livros.append(LivroConstituicaoObject(maoX, maoY - 12, vxBase * 0.95, vyBase - 0.55, gravidade=0.015))
        else:
            livros.append(LivroConstituicaoObject(maoX, maoY, vxBase, vyBase + 0.35, gravidade=0.018))

        self.contadorPoseAtaque = TEMPO_POSE_ATAQUE

    def atualizar(self, fase, lula, livros):
        self.xAnterior, self.yAnterior = self.x, self.y

        if not self.vivo:
            if self.contadorExplosao > 0:
                self.contadorExplosao -= 1
                if self.contadorExplosao % 8 == 0:
                    fase.particulas.explodir(self.x, self.y, self.largura, self.altura, paleta='fogo')
            return

        # ativa assim que o Lula se aproxima da arena do castelo
        if not self.ativo:
            if abs(lula.x - self.x) < DISTANCIA_ATIVAR_BOSS:
                self.ativo = True
            else:
                return

        if self.contadorInvencivel > 0:
            self.contadorInvencivel -= 1

        # olha sempre para o Lula quando está atacando
        cxBoss = self.x + self.largura / 2
        if self.contadorPoseAtaque > 0:
            self.contadorPoseAtaque -= 1
            self.direcao = -1 if lula.x < cxBoss else 1
        else:
            # patrulha horizontal pela arena
            vel = VELOCIDADE_BOSS_FURIA if self.emFuria() else VELOCIDADE_BOSS
            proxX = self.x + vel * self.direcaoAndar
            if proxX < self.limiteEsq:
                proxX = self.limiteEsq
                self.direcaoAndar = 1
            elif proxX + self.largura > min(self.limiteDir, fase.largura - 24):
                proxX = min(self.limiteDir, fase.largura - 24) - self.largura
                self.direcaoAndar = -1
            elif fase.colideSolido(*self.retangulo(x=proxX)):
                self.direcaoAndar = -self.direcaoAndar
                proxX = self.x
            self.x = proxX
            self.direcao = -1 if lula.x < cxBoss else 1

            # animação de caminhada: [walk_01, idle, walk_02, idle]
            self.contadorFrames += 1
            ticksPasso = 9 if self.emFuria() else 12
            if self.contadorFrames >= ticksPasso:
                self.contadorFrames = 0
                self.frameAndar = (self.frameAndar + 1) % 4

            # temporizador de ataque dos Livros Giratórios da Constituição
            self.contadorAtaque -= 1
            if self.contadorAtaque <= 0:
                self.lancarLivros(lula, livros)
                self.contadorAtaque = 68 if self.emFuria() else 102

        # gravidade (mantém os pés colados no piso da arena)
        self.vy = max(self.vy - self.gravidade, -self.velQuedaMax)
        passos = max(1, math.ceil(abs(self.vy)))
        passo = self.vy / passos
        for _ in range(passos):
            if fase.colideSolido(*self.retangulo(y=self.y + passo)):
                if passo < 0:
                    self.y = math.floor(self.y)
                self.vy = 0.0
                break
            self.y += passo

    def draw(self, sprites, alfa, alinhar):
        if not self.vivo or not self.texturas:
            return
        # pisca ao levar dano
        if self.contadorInvencivel > 0 and (self.contadorInvencivel // 3) % 2 == 0:
            return

        x = alinhar(self.xAnterior + (self.x - self.xAnterior) * alfa)
        y = alinhar(self.yAnterior + (self.y - self.yAnterior) * alfa)
        lado = 'esquerda' if self.direcao < 0 else 'direita'

        if self.contadorPoseAtaque > 0:
            tex = self.texturas[lado]['attack']
        elif not self.ativo:
            tex = self.texturas[lado]['idle']
        else:
            ciclo = ('walk_01', 'idle', 'walk_02', 'idle')
            tex = self.texturas[lado][ciclo[self.frameAndar]]

        dx = (self.largura - LARGURA_SPRITE_BOSS) / 2
        sprites.desenhar(tex, alinhar(x + dx), y, LARGURA_SPRITE_BOSS, ALTURA_SPRITE_BOSS)

    def drawHud(self, sprites, larguraTela, alturaTela):
        if not self.ativo or not self.vivo or not self.texBarraFundo:
            return
        projecao = np.array([
            [2 / larguraTela, 0,               0, -1],
            [0,               2 / alturaTela,  0, -1],
            [0,               0,              -1,  0],
            [0,               0,               0,  1],
        ], dtype=np.float32)

        largBarra = min(420, int(larguraTela * 0.45))
        altBarra = 18
        xBarra = (larguraTela - largBarra) // 2
        yBarra = alturaTela - 54

        sprites.comecar(projecao)
        # título acima da barra
        xTit = (larguraTela - self.larguraTitulo) // 2
        sprites.desenhar(self.texTitulo, xTit, yBarra + altBarra + 6, self.larguraTitulo, self.alturaTitulo)
        # moldura escura
        sprites.desenhar(self.texBarraFundo, xBarra - 3, yBarra - 3, largBarra + 6, altBarra + 6)
        # preenchimento proporcional à vida
        proporcao = max(0.0, self.vida / self.vidaMax)
        texFill = self.texBarraFuria if self.emFuria() else self.texBarraVida
        sprites.desenhar(texFill, xBarra, yBarra, round(largBarra * proporcao), altBarra)
        sprites.terminar()
