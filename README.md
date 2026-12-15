# Bandeira 3D - versao mobile (toque + Material 3)

## Rodar (PC, pra testar)
    pip install pygame-ce websocket-client
    python main.py
No PC o mouse vira um "dedo": arraste na esquerda (joystick), na direita (olhar), clique nos botoes.
Teclado continua valendo (WASD, espaco, shift, F, ESC).

## O que mudou
- main.py ....... controles de toque (multitoque), joystick analogico, HUD ajustado, qualidade grafica (192x108 / 256x144 / 320x180)
- touch.py ...... joystick flutuante, arrastar pra olhar, botoes BATER / PULAR / DESLIZAR / PAUSA
- m3.py ......... componentes Material 3 (botao, segmented, switch, slider, card, dialogo, icones)
- menu.py ....... menus M3: navigation rail, skins, amigos, ajustes, lobby, teclado na tela
- net.py ........ igual ao original (Photon online)

## Android Studio
Veja ANDROID_STUDIO.md (gerar_android_studio.sh gera o projeto Gradle). Build nao testado.
