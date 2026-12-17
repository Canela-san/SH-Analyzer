// A página do projeto: o botão do tema, as abas de instalação (a do sistema de quem visita já escolhida) e os botões
// de copiar. Sem este arquivo, a página continua inteira: o tema do sistema e os quatro jeitos de instalar à vista.
"use strict";

(function () {
  var raiz = document.documentElement;

  // O tema
  var botaoDoTema = document.querySelector(".tema");
  function rotuloDoTema() {
    var escuro = raiz.dataset.tema === "escuro";
    botaoDoTema.setAttribute("aria-label", escuro ? "Usar o tema claro" : "Usar o tema escuro");
  }
  if (botaoDoTema) {
    botaoDoTema.hidden = false;
    rotuloDoTema();
    botaoDoTema.addEventListener("click", function () {
      raiz.dataset.tema = raiz.dataset.tema === "escuro" ? "claro" : "escuro";
      try { localStorage.setItem("tema", raiz.dataset.tema); } catch (e) {}
      rotuloDoTema();
    });
  }

  // O sistema de quem visita
  function sistema() {
    var dados = navigator.userAgentData;
    var texto = ((dados && dados.platform) || navigator.platform || "") + " " + navigator.userAgent;
    if (/android|iphone|ipad|ipod/i.test(texto)) return null;
    if (/win/i.test(texto)) return "windows";
    if (/mac/i.test(texto)) return "macos";
    if (/fedora|arch|suse|manjaro/i.test(texto)) return "appimage";
    if (/linux|x11|cros/i.test(texto)) return "apt";
    return null;
  }
  var NOMES = { windows: "Windows", macos: "macOS", apt: "Linux", appimage: "Linux" };

  // As abas
  var lista = document.querySelector(".abas");
  if (lista) {
    var abas = Array.prototype.slice.call(lista.querySelectorAll('[role="tab"]'));
    var escolher = function (aba, focar) {
      abas.forEach(function (a) {
        var esta = a === aba;
        a.setAttribute("aria-selected", esta ? "true" : "false");
        a.tabIndex = esta ? 0 : -1;
        document.getElementById(a.getAttribute("aria-controls")).hidden = !esta;
      });
      if (focar) aba.focus();
    };
    lista.hidden = false;
    abas.forEach(function (aba, i) {
      aba.addEventListener("click", function () { escolher(aba, false); });
      aba.addEventListener("keydown", function (e) {
        var j = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: abas.length - 1 }[e.key];
        if (j === undefined) return;
        e.preventDefault();
        escolher(abas[(j + abas.length) % abas.length], true);
      });
    });
    var meu = sistema();
    escolher(document.getElementById("aba-" + (meu || "apt")), false);
    var baixar = document.getElementById("baixar");
    if (meu && baixar) baixar.textContent = "Baixar para " + NOMES[meu];
  }

  // Copiar
  Array.prototype.forEach.call(document.querySelectorAll(".copiar"), function (botao) {
    if (!navigator.clipboard) return;
    botao.hidden = false;
    botao.addEventListener("click", function () {
      var texto = document.getElementById(botao.dataset.copiar).innerText.trim();
      navigator.clipboard.writeText(texto).then(function () {
        botao.textContent = "Copiado";
        setTimeout(function () { botao.textContent = "Copiar"; }, 2000);
      }, function () {
        botao.textContent = "Selecione e copie";
      });
    });
  });
})();
