# 0006 — A janela aparece já pronta

- **Data:** 03/12/2026 (v1.1.2) · **Estado:** aceita

**Contexto.** A partida medida punha a janela na tela em 1,9 s, mas ela ficava parada até ~7,6 s: as áreas
montadas depois da primeira pintura e o SciPy disputando o GIL. Uma animação no mesmo processo também parava a cada
pedaço (até 1,5 s), porque montar widgets é trabalho da thread da interface.

**Decisão.** A janela só aparece quando já responde. Enquanto ela se monta, a tela de carregamento roda num processo
à parte (o mesmo executável com `--tela-de-carregamento`), lançado antes das importações pesadas, e some quando a
janela aparece.

**Consequências.**
- Ninguém clica numa janela que não responde; a espera tem uma animação que não trava.
- O tempo até a janela aparecer cresceu (o plano mestre mede e reduz na DES-05); a tela de carregamento tem de
  existir em cada sistema (o Wayland, o Dock do macOS) e pode ser desligada nas Configurações.
