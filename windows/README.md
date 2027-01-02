# PS para Windows — perfil Samsung Galaxy Book2

Esta edição nativa do PS é compilada a partir do cliente Chiaki-NG (C/C++ e Qt). O perfil padrão foi atualizado para o **Samsung Galaxy Book2 NP550XED** identificado nas especificações fornecidas: Intel Core i3-1215U (12ª geração), Intel UHD Graphics, 8 GB DDR4-3200 e SSD.

## Perfil aplicado

- Windows x64.
- PS4 Pro em rede local como cenário principal.
- H.264 para PS4.
- 1080p solicitado e 60 FPS solicitados; o console e o jogo determinam o que realmente será transmitido.
- OpenGL com preset Fast: mantém uma rota de renderização compatível e reduz trabalho gráfico desnecessário.
- Decodificador FFmpeg em modo automático por padrão, para aproveitar a aceleração de vídeo Intel disponível no driver.
- Retentativa em software caso o decodificador acelerado falhe ao inicializar.
- Recuperação por solicitação de quadro IDR após falha de FEC.
- Bitrate sugerido em 1080p: 20 Mbps na rede local e 12 Mbps no acesso remoto. O usuário pode alterar o valor nas configurações.
- Perfis e credenciais ficam isolados sob o nome de aplicativo PS; não reutilizam a pasta de configurações de outra instalação do Chiaki.

## Rede

O cliente usa a rota de rede configurada pelo Windows. Para jogar localmente, mantenha o PS4 e o notebook no mesmo roteador/sub-rede. Uma ligação Gigabit por adaptador USB-C/USB 3.x é a opção preferida; em Wi‑Fi, use 5 GHz, aproxime-se do roteador e evite VPN, repetidores congestionados e isolamento entre clientes. O Firewall do Windows deve permitir o PS nas redes privadas.

O aplicativo não força uma placa de rede específica e não contorna regras do roteador. A qualidade real depende de latência, perda de pacotes, interferência e da configuração do PS4.

## Compilação

O workflow `.github/workflows/build-ps-windows.yml` compila o código-fonte upstream em um runner Windows x64, fixa a revisão upstream usada no build, aplica `.github/scripts/patch-ps-windows.py` e publica:

- `PS-Windows-x64-Setup.exe` — instalador.
- `PS-Windows-x64-portable.zip` — versão portátil.

O executável é nativo; não é um site empacotado. O fluxo de Remote Play, autenticação, descoberta e streaming vem do motor Chiaki-NG com a camada de interface PS.

## Validação e limites

O build automatizado verifica compilação e empacotamento, mas não substitui um teste real no Galaxy Book2 e no PS4 Pro. A seleção automática de decoder só usa aceleração por hardware quando o driver Intel disponibiliza um caminho compatível; em caso de falha na inicialização, o aplicativo tenta software. Artefatos verdes ou quadros corrompidos ainda precisam ser verificados no equipamento real.

1080p/60 é um perfil solicitado, não uma garantia de que todo jogo ou condição de rede entregue 60 quadros por segundo. A estabilidade deve ser confirmada em uma sessão real.

## Licença e créditos

O núcleo Chiaki-NG é licenciado sob AGPL-3.0. O PS deve preservar avisos de copyright, fornecer o código-fonte correspondente das modificações distribuídas e manter os termos da licença. O projeto não é afiliado nem endossado pela Sony Interactive Entertainment.
