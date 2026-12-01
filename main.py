import os
import glfw
from just_playback import Playback
from OpenGL.GL import *
from math import *
from lulaObject import *
from faseObject import *
from camera import *
from texture import *
from spriteRenderer import SpriteRenderer
from textoObject import TextoObject
from salvamento import carregarFase, salvarFase

# fases em ordem: pasta dentro de textures/, arte e mapa de colisão (a zona amarela marca o fim)
FASES = [
    {'pasta': 'fase', 'imagem': 'fase-teste.png', 'colisao': 'fase-colisao-teste.png'},
    {'pasta': 'fase2', 'imagem': 'fase2.png', 'colisao': 'fase2-colisao.png'},
    {'pasta': 'fase3', 'imagem': 'fase3.png', 'colisao': 'fase3-colisao.png'},
    {'pasta': 'fase4', 'imagem': 'fase4.png', 'colisao': 'fase4-colisao.png'},
]

# continua da fase salva (morrer sempre volta para o começo da fase atual)
faseAtual = carregarFase(len(FASES))
fase = FaseObject(**FASES[faseAtual], escala=1)  # tamanho original da arte (a colisão acompanha a escala)
# posição inicial do Lula acompanha a escala da fase; o tamanho dele não muda
lula = LulaObject(x=60.0 * fase.escala, y=200.0 * fase.escala)

ZOOM = 1.5                                   # câmera 1.5x mais perto que antes (antes mostrava 512 px de altura)
camera = Camera(alturaVisivel=fase.altura / ZOOM)

sprites = SpriteRenderer()                   # desenha blocos e texto
mensagemFase = TextoObject('Passou de fase!')
mensagemVitoria = TextoObject('Boss derrotado! Voce venceu!')

velocidade = 2.5    # pixels do mundo por update

# música de fundo (just_playback: biblioteca só de tocar áudio)
PASTA_MUSICAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'songs')
VOLUME_MUSICA = 0.05    # bem baixo, só de fundo (0 a 1)
# faixas de fundo: a padrão, a do castelo (última fase) e a da luta contra o boss Flávio Bolsonaro
ARQUIVOS_MUSICA = {
    'padrao': os.path.join(PASTA_MUSICAS, 'BackGroundSong.mp3'),
    'castelo': os.path.join(PASTA_MUSICAS, 'castleSong.mp3'),
    'boss': os.path.join(PASTA_MUSICAS, 'FlavioBoss_song.mp3'),
}
musicas = {}            # nome da faixa -> Playback (só as que carregaram)
faixaAtual = None       # nome da faixa de fundo que está valendo agora
# música do Lulatron: enquanto o power-up dura, a música de fundo pausa e esta toca
ARQUIVO_MUSICA_LULATRON = os.path.join(PASTA_MUSICAS, 'lulatron.mp3')
musicaLulatron = None
tocandoLulatron = False
tecla_c_anterior = False
teclas_fase_anteriores = {}

def init():
    glClearColor(0.0, 0.0, 0.0, 1.0)

    # transparência do PNG
    glEnable(GL_BLEND)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    sprites.init()
    mensagemFase.init()
    mensagemVitoria.init()
    fase.init()                         # shader, VAO/VBO e textura da fase
    lula.init()                         # cria shader, VAO, VBO e carrega os sprites

def carregarMusica(arquivo):
    # sem placa de som / arquivo faltando: devolve None e o jogo roda sem essa faixa
    try:
        m = Playback()
        m.load_file(arquivo)
        m.set_volume(VOLUME_MUSICA)
        m.loop_at_end(True)             # ao chegar no fim, volta para o começo
        return m
    except Exception as erro:
        print('Sem áudio (%s):' % os.path.basename(arquivo), erro)
        return None

def iniciarAudio():
    global musicaLulatron
    for nome, arquivo in ARQUIVOS_MUSICA.items():
        m = carregarMusica(arquivo)
        if m:
            musicas[nome] = m
    musicaLulatron = carregarMusica(ARQUIVO_MUSICA_LULATRON)
    tocarMusica()

def faixaDesejada():
    # fases normais: música padrão. Última fase (castelo): castleSong até o boss acordar,
    # FlavioBoss durante a luta e, com o boss derrotado, volta a padrão
    if faseAtual != len(FASES) - 1:
        return 'padrao'
    boss = fase.boss
    if boss is not None and not boss.vivo:
        return 'padrao'
    if boss is not None and boss.ativo:
        return 'boss'
    return 'castelo'

def atualizarMusicaFundo():
    # troca de faixa quando a situação muda (entrou na luta, boss morreu...). A nova começa do início;
    # se o Lulatron estiver tocando, ela só começa quando ele acabar
    global faixaAtual
    desejada = faixaDesejada()
    if desejada == faixaAtual:
        return
    if faixaAtual in musicas:
        musicas[faixaAtual].stop()
    faixaAtual = desejada
    if not tocandoLulatron and faixaAtual in musicas:
        musicas[faixaAtual].play()

def atualizarMusicaLulatron():
    # começou o Lulatron: pausa a música de fundo (guarda onde parou) e toca a dele do começo.
    # acabou: para a dele e a de fundo continua de onde estava (ou começa, se trocou de faixa no meio)
    global tocandoLulatron
    fundo = musicas.get(faixaAtual)
    if lula.temLulatron() and not tocandoLulatron:
        tocandoLulatron = True
        if fundo:
            fundo.pause()
        if musicaLulatron:
            musicaLulatron.stop()
            musicaLulatron.play()
    elif not lula.temLulatron() and tocandoLulatron:
        tocandoLulatron = False
        if musicaLulatron:
            musicaLulatron.stop()
        if fundo:
            if fundo.active:            # estava pausada: continua de onde parou
                fundo.resume()
            else:                       # faixa nova que ainda não tinha começado
                fundo.play()

def tocarMusica():
    # para tudo e toca do começo a faixa certa para o momento (stop volta a posição para 0)
    global faixaAtual
    pararMusica()
    faixaAtual = faixaDesejada()
    if faixaAtual in musicas:
        musicas[faixaAtual].play()

def pararMusica():
    # para tudo (inclusive a do Lulatron): usado na morte
    global tocandoLulatron
    tocandoLulatron = False
    for m in musicas.values():
        m.stop()
    if musicaLulatron:
        musicaLulatron.stop()

def areaVisivel():
    # saindo da fase a câmera fica parada: a área visível é onde ela parou
    if lula.saindoDaFase:
        return camera.x, camera.x + camera.larguraVisivel
    # o que a câmera mostra seguindo o Lula agora (calculado direto da posição dele,
    # então funciona igual mesmo logo depois de reiniciar, antes do próximo desenho)
    return camera.areaVisivelX(lula.x, fase.largura)

def reiniciarFase():
    fase.reiniciar()
    lula.reiniciar()
    mensagemFase.visivel = False
    mensagemVitoria.visivel = False
    fase.ativarInimigos(areaVisivel())  # os que já estão na tela do começo fazem parte da cena inicial
    tocarMusica()                       # a música recomeça junto com a fase

def carregarFaseIndice(window, indice, manterVida=True):
    # troca a fase inteira (arte, colisão, blocos, inimigos, boss) pela fase escolhida e salva o progresso
    global fase, faseAtual
    faseAtual = indice % len(FASES)
    salvarFase(faseAtual)

    fase.delete()                       # libera as texturas/buffers da fase que acabou
    fase = FaseObject(**FASES[faseAtual], escala=1)
    fase.init()

    # a câmera mostra a altura do mundo da nova fase (com o mesmo zoom)
    camera.alturaVisivel = fase.altura / ZOOM
    larg, alt = glfw.get_framebuffer_size(window)
    if larg > 0 and alt > 0:
        camera.ajustarTela(larg, alt)

    lula.reiniciar(manterVida=manterVida)
    mensagemFase.visivel = False
    mensagemVitoria.visivel = False
    fase.ativarInimigos(areaVisivel())
    tocarMusica()

def irParaProximaFase(window):
    # depois da última fase o jogo volta para a primeira
    carregarFaseIndice(window, faseAtual + 1, manterVida=True)

def update(window):
    # devolve True quando carregou uma fase nova (o loop principal descarta o tempo gasto carregando)
    global tecla_c_anterior

    # tecla C liga/desliga a visualização da colisão por cima da arte
    tecla_c = glfw.get_key(window, glfw.KEY_C) == glfw.PRESS
    if tecla_c and not tecla_c_anterior:
        fase.mostrarColisao = not fase.mostrarColisao
    tecla_c_anterior = tecla_c

    # teclas 1..4 permitem pular direto para qualquer fase (útil para testar/demonstrar)
    for idx, tecla in enumerate((glfw.KEY_1, glfw.KEY_2, glfw.KEY_3, glfw.KEY_4)):
        if idx >= len(FASES):
            break
        pressionada = glfw.get_key(window, tecla) == glfw.PRESS
        if pressionada and not teclas_fase_anteriores.get(tecla, False) and idx != faseAtual:
            teclas_fase_anteriores[tecla] = True
            carregarFaseIndice(window, idx, manterVida=True)
            return True
        teclas_fase_anteriores[tecla] = pressionada

    # vida chegou a 0 -> o mundo congela enquanto roda a animação de morte do Lula,
    # e só depois de 2 s a fase inteira reinicia do começo
    if lula.morto():
        if lula.contadorMorte == 1:     # primeiro update da animação de morte: a música para
            pararMusica()
        if lula.terminouMorte():
            reiniciarFase()
        return False

    # inimigos andando, contato com o Lula e partículas dos blocos quebrados
    # (continua rodando durante a saída; o Lula não leva dano nesse tempo)
    fase.atualizar(lula, areaVisivel())
    atualizarMusicaFundo()             # castelo / boss / padrão conforme a situação
    atualizarMusicaLulatron()

    if lula.saindoDaFase:
        # andando sozinho para a direita: quando sumir da tela, começa a próxima fase
        if lula.saiuDaTela(camera.x + camera.larguraVisivel):
            irParaProximaFase(window)
            return True
        return False

    # encostou na parte amarela -> passou de fase: perde o controle e sai andando pela direita
    if fase.colideChegada(*lula.hitbox(lula.x, lula.y)):
        if fase.boss is not None:
            mensagemVitoria.visivel = True
        else:
            mensagemFase.visivel = True
        lula.comecarSaida()
    return False


def render(window, alfa):
    # alfa: quanto já passou do próximo update (0 a 1), para desenhar entre o estado anterior e o atual
    larg, alt = glfw.get_framebuffer_size(window)
    if larg == 0 or alt == 0:           # janela minimizada
        return
    glViewport(0, 0, larg, alt)
    camera.ajustarTela(larg, alt)

    # a fase fica parada, quem se move é a câmera atrás do Lula
    # (segue a posição suavizada e alinhada, a mesma usada para desenhar o Lula -> ele não treme)
    # morrendo ou saindo da fase: a câmera fica parada onde estava, para o Lula sair da tela
    if not lula.morto() and not lula.saindoDaFase:
        lx, ly = lula.posicaoDesenho(alfa)
        camera.seguir(camera.alinhar(lx), camera.alinhar(ly), fase.largura, fase.altura)

    glClear(GL_COLOR_BUFFER_BIT)

    projecao = camera.matrizProjecao()
    # mundo congelado durante a morte: desenha no estado atual (sem interpolar, senão treme)
    alfaMundo = 1.0 if lula.morto() else alfa
    fase.draw(projecao, sprites, alfaMundo, camera.alinhar)  # arte + blocos + inimigos + boss (+ colisão no debug)
    lula.draw(projecao, alfa, camera.alinhar)
    fase.drawHud(sprites, larg, alt)         # barra de vida do boss no topo da tela
    mensagemFase.draw(sprites, larg, alt)    # por cima de tudo, em coordenadas da tela
    mensagemVitoria.draw(sprites, larg, alt)

def main():
    glfw.init()

    # pede um contexto OpenGL 3.3 core (necessário para VAO/VBO + GLSL 330)
    glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
    glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
    glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
    glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, True)

    window = glfw.create_window(1024, 512, 'Super Lula', None, None)
    glfw.make_context_current(window)
    glfw.swap_interval(1)

    # a câmera precisa saber o tamanho da janela antes do primeiro update (spawn dos inimigos)
    camera.ajustarTela(*glfw.get_framebuffer_size(window))
    init()
    fase.ativarInimigos(areaVisivel())
    iniciarAudio()

    FPS_ALVO = 60.0
    TEMPO_POR_ATUALIZACAO = 1.0 / FPS_ALVO

    last_time = glfw.get_time()
    acumulador = 0.0

    while not glfw.window_should_close(window):
        current_time = glfw.get_time()
        delta_tempo = current_time - last_time
        last_time = current_time

        acumulador += delta_tempo
        glfw.poll_events()

        while acumulador >= TEMPO_POR_ATUALIZACAO:

            # Movimento do Lula (A/D ou setas), pulo (W/↑/espaço), gravidade, colisão e animação
            lula.mover(window=window, fase=fase, velocidade=velocidade)

            trocouFase = update(window)

            acumulador -= TEMPO_POR_ATUALIZACAO

            if trocouFase:
                # carregar a fase nova demora um pouco: esse tempo não vira uma enxurrada de updates
                acumulador = 0.0
                last_time = glfw.get_time()
                break

        render(window, acumulador / TEMPO_POR_ATUALIZACAO)
        glfw.swap_buffers(window)

    lula.delete()
    fase.delete()
    mensagemFase.delete()
    mensagemVitoria.delete()
    sprites.delete()
    pararMusica()
    glfw.terminate()

if __name__ == '__main__':
    main()
