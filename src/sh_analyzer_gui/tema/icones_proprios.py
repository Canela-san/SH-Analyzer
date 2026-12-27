"""Os ícones que o Lucide (``lucide.py``) não cobre com o sentido que têm aqui: os de alinhar, os do texto e os dos objetos
da página das Figuras. Desenhados para o aplicativo, no mesmo quadro de 24 px e com o mesmo traço."""

CAMINHOS_PROPRIOS = {
    "alinhar_esquerda": "M3 3v18 M7 5.5h13v4.5H7z M7 14h8v4.5H7z",
    "alinhar_centro": "M12 2v3.5 M12 10v4 M12 18.5V22 M5 5.5h14V10H5z M8 14h8v4.5H8z",
    "alinhar_direita": "M21 3v18 M4 5.5h13V10H4z M9 14h8v4.5H9z",
    "alinhar_cima": "M3 3h18 M5.5 7H10v13H5.5z M14 7h4.5v8H14z",
    "alinhar_meio": "M2 12h3.5 M10 12h4 M18.5 12H22 M5.5 5H10v14H5.5z M14 8h4.5v8H14z",
    "alinhar_baixo": "M3 21h18 M5.5 4H10v13H5.5z M14 9h4.5v8H14z",
    "distribuir_x": "M3 3v18 M21 3v18 M9 7h6v10H9z",
    "distribuir_y": "M3 3h18 M3 21h18 M7 9h10v6H7z",
    "mesma_largura": "M4 4h16v5H4z M4 17h16 M7 14l-3 3 3 3 M17 14l3 3-3 3",
    "mesma_altura": "M4 4h5v16H4z M17 4v16 M14 7l3-3 3 3 M14 17l3 3 3-3",
    "mesmo_tamanho": "M3 3h12v12H3z M9 19v2h12V9h-2",
    "agrupar": "M3 7V4h3 M18 4h3v3 M21 17v3h-3 M6 20H3v-3 M7 8h6v5H7z M11 11h6v5h-6z",
    "negrito": "M7 4h6a4 4 0 0 1 0 8H7z M7 12h7a4 4 0 0 1 0 8H7z",
    "italico": "M10 4h8 M6 20h8 M14 4l-4 16",
    "sobrescrito": "M4 20l9-11 M13 20L4 9 M16.5 4.5a2 2 0 0 1 4 0c0 1.7-4 2.6-4 4.7h4.3",
    "subscrito": "M4 4l9 11 M13 4L4 15 M16.5 15.5a2 2 0 0 1 4 0c0 1.7-4 2.6-4 4.7h4.3",
    "texto_a_esquerda": "M4 6h16 M4 12h10 M4 18h13",
    "texto_no_meio": "M4 6h16 M7 12h10 M5.5 18h13",
    "texto_a_direita": "M4 6h16 M10 12h10 M7 18h13",
    "preencher": "M12 3s7 6.3 7 11.2a7 7 0 0 1-14 0C5 9.300 12 3 12 3z",
    "chaveta": "M3 17c0-3.500 1-5 4-5h2c2 0 3-1 3-4 0 3 1 4 3 4h2c3 0 4 1.500 4 5",
    "poligono": "M12 3l9 7-3.500 11h-11L3 10z",
    "balao": "M4 4h16v12h-9l-5 5v-5H4z",
    "equacao": "M3 13h3l3 7 4-16h8",
    "qr": "M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M14 14h2 M20 14v2 M14 20v-2 M18 18h2v2",
    "quebrada": "M3 19l6-12 6 12 6-14",
    "chamada": "M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0z M10.500 9l2-1.500v9",
    "legenda": "M3 6h5 M12 6h9 M3 12h5 M12 12h7 M3 18h5 M12 18h9",
    "espessuras": "M4 5h16 M4 11.500h16 M4 12.500h16 M4 18h16 M4 19h16 M4 20h16",
    "virar": "M4 10V4h9v6 M11 20h9v-9H11z M16 4c2.500 0 4 1.500 4 4 M18 6l2 2 2-2",
}

__all__ = ["CAMINHOS_PROPRIOS"]
