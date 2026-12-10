"""O desenho da figura com o Matplotlib (a F5.2; docs/gui-plan.md, 10.1 e 10.3), sem Qt: a figura do projeto
(``figura.py``) vira uma página do Matplotlib no tamanho dela, que a prévia (a área Figuras) e a exportação (a F5.4)
usam iguais.

**Os dados vêm de fora** (:class:`DadosDaFigura`): quem desenha não sabe de capturas abertas, de materializações nem
de temas. Para cada traço de tempo, a pirâmide e as amostras (as do canal ou as da materialização), a taxa, o início,
a conversão para a unidade física, a cor e o nome; para cada traço de espectro, o desenho já calculado pela vista
(``espectros.Desenho``) e o rótulo do eixo; e a janela que a vista mostra (os limites de um painel ligado sem limites
próprios).

**A vista de tempo** sai como ela está na tela: uma faixa por eixo (a mesma ordem, o tempo compartilhado e os números
do tempo só embaixo), ou todos os traços num eixo se ela sobrepõe. Os limites do y são os extremos exatos da janela
(pela pirâmide, com as pontas lidas das amostras), com 4 % de folga; os de um painel com ``limites_y`` valem quando a
vista tem uma faixa só.

**A fidelidade** (10.3): cada traço é reduzido pelo M4 (a primeira, a mínima, a máxima e a última amostra de cada
coluna, nos instantes delas) em 2 colunas por pixel do dispositivo final, **alinhadas aos pixels do eixo**: o desenho
tem duas passadas, a primeira acha o leiaute (os eixos, os rótulos, os limites já fixos) e a segunda reduz cada traço
nas colunas que caem sobre os pixels. Na linha de 1 pixel, a curva reduzida pinta o que a de todos os pontos pinta
(Jugel et al., 2014); no traço mais grosso da página, a borda do traço pode mudar de 1 pixel (ela depende da posição
de cada ponto dentro da coluna): ``tests/dados/test_gui_desenho_da_figura.py`` compara as duas pixel a pixel (a distância
de Hausdorff de 1 pixel, ~5 % dos pixels de tinta na borda, nenhum pico perdido). Um eixo de 1 000 px desenha ~8 000
pontos de uma captura de qualquer tamanho. ``exato=False`` (a prévia na tela) troca a leitura das amostras pela
envoltória da pirâmide, com a primeira e a última de cada coluna lidas direto: o mesmo desenho a olho, sem ler a
captura inteira. ``todos_os_pontos=True`` desliga a redução.

**Os números** saem no idioma da figura (o separador decimal, o sinal de menos tipográfico) e com o prefixo do SI comum
ao eixo ("Tensão (kV)"); o tempo em ms abaixo de 2 s, como o ``adc_tool``. O painel pode fixar o prefixo de cada eixo
e trocar o nome da grandeza (a unidade vem sempre atrás, com o prefixo dos números).

**O estilo de cada elemento** (F5.7): o da figura vai nos ``rcParams`` (:func:`parametros_do_estilo`: as letras, as
espessuras, as marcas, a moldura, a grade), e o de cada traço do painel (``Painel.tracos``: a cor, a espessura, o
tracejado, o marcador, o nome) e a legenda (num canto, fora do eixo ou nenhuma) vão nos artistas. Os marcadores ficam
espaçados na linha (:data:`MARCADORES_POR_EIXO` por eixo, defasados entre os traços), e não em cada ponto da redução.
**Os textos do usuário** (os nomes, os rótulos) aceitam a matemática do mathtext (``$\\Delta t$``); um que o mathtext
não entende sai como foi escrito, sem derrubar o desenho (:func:`erro_no_texto` diz por quê).

**O LaTeX de verdade** (``Estilo.latex``, o ``usetex`` do Matplotlib): o texto inteiro composto pelo LaTeX instalado
(o ``latex`` e o ``dvipng``), com os comandos dele (``\textbf``, o ``\text`` da AMS...). Fora da matemática, o ``%``, o ``&``, o ``#``
e o ``^`` valem como letras (:func:`para_o_latex`). Sem o LaTeX, ou com um texto que ele recusa, a figura sai pelo
mathtext, e :attr:`PaginaDesenhada.aviso_do_latex` diz por quê (a conferência o mostra).

**As anotações e o inset** (F5.8): as anotações da vista (``dados/anotacoes.py``: o texto, a seta, a região e a cota)
vão sobre os traços, na faixa delas, nas unidades do eixo; uma fora dos limites não aparece. O inset é um eixo dentro
do painel (num canto, ``Painel.inset``) com os mesmos traços da faixa dele no trecho ampliado: as curvas dele são
reduzidas nas colunas dos pixels dele, como as do eixo, e as linhas de ligação saem do retângulo do trecho.

**As vistas que ainda não entram** (as bandas, o espectrograma, os harmônicos) deixam o painel com um aviso; o
espectro congelado também (a cópia da vista não guarda o espectro, e recalculá-lo fica para depois).
"""
