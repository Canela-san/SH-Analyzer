# 0007 — A página das Figuras em camadas

- **Data:** 26/12/2026 (v1.5.0) · **Estado:** aceita

**Contexto.** A página das Figuras era uma imagem só, feita pelo Matplotlib. Qualquer edição a refazia inteira (0,36 s
aqui, 0,71 s num computador fraco), e um objeto arrastado não acompanhava a mão. Refazer o desenho em Qt daria a
velocidade, mas a tela e o arquivo sairiam de dois programas: as quebras de linha, a matemática e as posições nunca
seriam as mesmas, e o arquivo é o que vai para a revista.

**Decisão.** O Matplotlib continua sendo o único que desenha. Cada painel e cada objeto vira uma camada: uma imagem
transparente com o lugar dela na página. A folha, em Qt, só empilha as camadas. Mover, esticar, girar, reordenar e esconder
usam a camada que já existe; mudar um texto ou uma curva refaz só a camada dela, numa thread de trabalho, sobre a mesma
página viva. A exportação usa as mesmas funções de desenho, na página inteira.

**Consequências.**
- Mover um objeto leva ~3 ms por quadro numa folha A4 com 30 objetos e 4 painéis; um texto novo aparece em ~27 ms, e uma
  curva, em ~75 ms.
- A tela e o arquivo são iguais, menos o serrilhado das bordas; um teste compara os dois.
- As contas da página (o lugar, o encaixe, a ordem) ficam em `dados/`, em milímetros e sem Qt.
- Enquanto um objeto é esticado, a camada dele é uma imagem esticada; ao soltar, ela é refeita.
- A página viva pertence a uma thread de cada vez: a área a entrega à tarefa e só a usa de novo quando ela volta.
- Cada camada ocupa memória própria: a imagem é só do tamanho do que o objeto cobre.
