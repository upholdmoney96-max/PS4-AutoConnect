# PS para Windows — edição nativa

Esta pasta documenta a edição Windows x64 do PS. O aplicativo é compilado a partir do cliente nativo Chiaki-NG (C/C++ e Qt), com uma camada de identidade visual PS e perfil de compatibilidade para o notebook Intel Core i7-4600M / Intel HD Graphics 4600 / 8 GB.

## Perfil inicial

- Windows 10 x64.
- PS4 Pro via Remote Play.
- H.264 para PS4.
- 720p como perfil inicial de vídeo do PS4, com 60 FPS solicitados quando o console/jogo suportar.
- OpenGL como renderizador padrão de compatibilidade, com o preset de renderização rápida.
- Entrada de rede pelo adaptador Ethernet quando estiver conectado por cabo.
- Configurações e perfis isolados sob o nome de aplicativo PS; não reutiliza a pasta de configurações de outra instalação do Chiaki.

## Compilação

O workflow `.github/workflows/build-ps-windows.yml` compila o código-fonte upstream em um runner Windows x64, fixa a revisão upstream usada no build, aplica `.github/scripts/patch-ps-windows.py` e publica:

- `PS-Windows-x64-Setup.exe` — instalador.
- `PS-Windows-x64-portable.zip` — versão portátil.

O executável é nativo; não é um site empacotado. O fluxo de Remote Play, autenticação e streaming vem do motor Chiaki-NG.

## Limites e validação

O build automatizado verifica compilação e empacotamento, mas não substitui um teste real no notebook e no PS4 Pro. O OpenGL é escolhido como padrão porque o hardware Intel HD Graphics 4600 é antigo; a decodificação por hardware só será considerada disponível depois de confirmarmos o driver e o decoder oferecido no Windows. Não prometemos 1080p/60 estável antes de medir a máquina real.

## Licença e créditos

O núcleo Chiaki-NG é licenciado sob AGPL-3.0. O PS deve preservar os avisos de copyright, fornecer o código-fonte correspondente das modificações distribuídas e manter os termos da licença. O projeto não é afiliado nem endossado pela Sony Interactive Entertainment.
