# PS para Windows — Samsung Book (Intel Core i3-10110U)

Esta edição nativa do PS é compilada a partir do cliente Chiaki-NG (C/C++ e Qt). O perfil foi ajustado para as especificações confirmadas do notebook: **Intel Core i3-10110U, Intel UHD Graphics integrada, 8 GB de RAM e Windows 11 Home Single Language 64 bits, versão 26H2 (compilação 26300.10251)**.

## Perfil aplicado

- Sistema-alvo: Windows 11 Home Single Language 26H2, x64. A edição Single Language não requer binário separado.
- PS4 Pro em rede local como cenário principal.
- H.264 para PS4.
- Resolução 1080p e 60 FPS solicitados; a taxa efetiva depende do console, do jogo, do driver e da rede.
- Renderização OpenGL com preset Fast para reduzir o trabalho gráfico da GPU integrada.
- Decodificação FFmpeg automática, permitindo que o driver Intel disponibilize aceleração por hardware quando compatível.
- Retentativa em software caso a inicialização do decodificador acelerado falhe.
- Recuperação por solicitação de quadro IDR após falha de FEC.
- Bitrate sugerido: 20 Mbps na rede local e 12 Mbps no acesso remoto, ajustável nas configurações.
- Configurações do aplicativo isoladas sob o nome PS.

## Rede

Para jogar localmente, mantenha o PS4 e o notebook na mesma rede do roteador. Ethernet é preferível quando disponível; no Wi‑Fi, use 5 GHz, aproxime o notebook do roteador e evite VPN, repetidores congestionados e isolamento entre dispositivos. Permita o PS nas redes privadas do Firewall do Windows.

O aplicativo usa a rota de rede do Windows e não força uma interface específica. A qualidade depende de latência, perda de pacotes, interferência e configuração do PS4.

## Compilação

O workflow `.github/workflows/build-ps-windows.yml` compila o cliente nativo em runner Windows x64 e publica:

- `PS-Windows-x64-Setup.exe` — instalador.
- `PS-Windows-x64-portable.zip` — versão portátil.

O aplicativo é nativo, não um site empacotado. A descoberta, autenticação e transmissão Remote Play usam o motor Chiaki-NG com a interface PS.

## Validação e limites

A compilação automatizada verifica compilação e empacotamento, mas não substitui um teste real no Samsung Book com Windows 11 26H2 e no PS4 Pro. A decodificação automática só usa aceleração quando o driver oferece um caminho compatível; se a inicialização falhar, o aplicativo tenta decodificação por software.

1080p/60 é um perfil solicitado, não uma garantia de desempenho constante em todos os jogos ou condições de rede. A estabilidade e a taxa real de quadros precisam ser verificadas durante uma sessão no notebook.

## Licença e créditos

O núcleo Chiaki-NG é licenciado sob AGPL-3.0. A distribuição deve preservar os avisos de copyright e cumprir as condições da licença, incluindo disponibilizar o código-fonte correspondente das modificações distribuídas. O projeto não é afiliado nem endossado pela Sony Interactive Entertainment.
