# PlayStation — Remote Play nativo para LG webOS

O **PlayStation** é um cliente Remote Play nativo para TVs LG webOS, derivado do projeto aberto Hotaru e integrado ao motor libchiaki/chiaki-ng. O pacote usa o identificador webOS `com.play.tv`, mantendo a identidade do aplicativo nas atualizações.

## O que está incluído

- Conexão Remote Play por rede local e pela PlayStation Network, usando os fluxos implementados no motor Chiaki.
- Descoberta de consoles na rede, lista de dispositivos vinculados à conta PSN e tentativa de conexão local antes da rota PSN quando disponível.
- Decodificação de vídeo pelo NDL DirectMedia da TV; áudio Opus convertido para PCM estéreo.
- Perfil efetivo único entre a negociação Chiaki e o NDL: PS4 usa H.264/SDR; PS5 usa o codec solicitado quando suportado pela TV. A inicialização do decoder é validada antes de iniciar uma sessão.
- Painel de transmissão com taxa recebida, perdas, recuperação FEC, descartes, ocupação da fila de vídeo, buffer NDL, intervalos entre frames, tempo de envio ao NDL e descartes UDP quando o sistema os informa.
- Perfis de transmissão, suavização configurável, controles de áudio com perfis e equalização opcional.
- Interface em português, navegação pelo controle da TV/controle de jogo e ícone próprio.

## Perfil recomendado para PS4 Pro e TV 4K de 60 Hz

O PS4 transmite em até 1080p no Remote Play; a TV pode ampliar a imagem para o painel 4K. O perfil equilibrado do app usa 1080p/60, H.264 e 15 Mbps. Há um perfil de maior banda de 20 Mbps. O PS4 usa H.264; não se força H.265/HDR em um console que não fornece esse formato.

A versão 3.8.0 mantém a fila FIFO de vídeo limitada a 24 buffers, preserva a ordem e prioriza o trabalhador que alimenta o decodificador. O padrão de suavização passa de 100 ms para 50 ms: reduz atraso extra em rede cabeada sem eliminar totalmente a margem contra pequenas oscilações. A atualização migra apenas o antigo padrão automático de 100 ms; escolhas explícitas de 0, 150 ou 200 ms são preservadas. O diagnóstico mostra a ocupação da fila e o tempo de envio ao NDL. Isso reduz trabalho de espera e atraso configurado, mas não cria frames que o jogo não renderizou nem prova desempenho em uma TV física.

## Compilação e instalação

A compilação oficial é executada pelo GitHub Actions em um runner Linux ARM64 com o SDK nativo do webOS. Ao finalizar:
1. Abra a execução em **Actions**.
2. Baixe o artefato `PS-native-webOS-3.8.0`.
3. Instale o arquivo `PS-3.8.0-arm.ipk` usando o webOS Dev Manager ou `ares-install`.

A TV precisa estar com Developer Mode ativo e a conexão de instalação configurada no computador. O IPK mantém o app ID `com.play.tv` para atualizar o mesmo aplicativo.

## Limites e validação

A compilação e os testes automatizados verificam a compilação nativa, os testes de comportamento do núcleo e o conteúdo do IPK. Eles não comprovam FPS estável, latência de controle ou qualidade de imagem em uma TV física. Esses resultados dependem do console, jogo, rede, firmware e decoder. O painel de diagnóstico ajuda a distinguir perdas de rede, fila de vídeo e tempo de processamento do NDL.

O Remote Play não é uma captura 4K do PS4. O cliente não cria frames que o jogo não renderizou; jogos com limite interno de 30 fps continuam oferecendo movimento de 30 fps, mesmo que a conexão e a saída da TV operem a 60 Hz.

## Segurança, código aberto e licenças

O projeto usa os mecanismos de autenticação da PlayStation Network implementados no Chiaki. Não contorna autenticação, não adivinha códigos de pareamento e não extrai credenciais privadas do console. Trate tokens PSN, arquivos de configuração e chaves de registro como segredos; não os publique.

O código-base Hotaru e a integração libchiaki/chiaki-ng mantêm suas respectivas licenças e avisos de terceiros. Consulte os arquivos `LICENSE` e `THIRD_PARTY_NOTICES.md` no código-fonte antes de redistribuir modificações.

## Play 3.8.3 — Network receive path

- Isolated high-frequency stream statistics from the app/event mutex to reduce contention in the video receive callback.
- Record and surface the effective kernel-reported UDP `SO_RCVBUF` value and report when the TV kernel caps the requested buffer.
- Preserve the existing 4 MiB receive-buffer request, 5% packet-loss policy, FEC recovery, IDR requests, automatic profile downgrade, PSN authentication and LAN discovery.
- This release requires real gameplay validation on the target LG webOS TV; build and host regression results do not establish a measured FPS or latency gain.


## Play 3.8.4 — network connection recovery

- Treat any unrecognized local-session failure during connection startup as eligible for one fallback attempt through the console's already-paired PSN route. The route preference is not permanently changed.
- Record the original Chiaki reason text and numeric code in the log; display a useful code-bearing explanation instead of a bare `Unknown` for unmapped local failures.
- Add a bounded connection watchdog: after 20 seconds without LAN handshake progress, try the saved PSN route once when available; PSN receives a longer inactivity window and a 90-second hard limit.
- Keep the streaming decoder, codec negotiation, LAN discovery and PSN authentication paths intact. Host/build checks still cannot substitute for testing on the LG TV and the home network.


## Play 3.8.5 — PSN RUDP error handling

- Fix the Chiaki PSN control-channel RUDP INIT/COOKIE failure path: it previously returned an error while leaving the quit reason at `NONE` (numeric code 0).
- Map an actual RUDP connection failure to `CTRL_CONNECT_FAILED` and preserve the concrete Chiaki network error text (for example, timeout/cancel) in the session event and log.
- Treat an intentional cancellation as `STOPPED`, not as a connection error.
- This corrects the false `Chiaki 0 / 0x00000000` diagnostic and exposes the actual PSN control-path failure. A successful build still needs a real connection test on the TV.


## Play 3.8.6 — PSN connection recovery

- Extend the PSN holepunch/RUDP registration wait from 10 to 60 seconds; align the PSN inactivity watchdog at 75 seconds and retain a 90-second hard limit for the whole attempt.
- Release the Chiaki session mutex before stopping and joining the registration worker, preventing its callback from deadlocking against the session thread.
- Preserve PSN registration failures separately from intentional cancellation, and report a specific reason for previously unmapped session exits.
- Fail immediately when the PSN control RUDP socket cannot initialize; add stage-specific diagnostics for control-channel, data-holepunch, MTU and ECDH startup failures.
- Log concrete Chiaki error text for PSN registration RUDP INIT/COOKIE and response failures.
- This source-level correction still requires a real connection test on the LG TV and PS4 Pro.


## Play 3.9.0 — codec efetivo e inicialização do decoder

- Corrige uma divergência no caminho PS4: a negociação Remote Play já forçava H.264, mas o NDL podia ser inicializado usando o codec salvo na configuração (por padrão, H.265). Agora a negociação Chiaki e a abertura do NDL consomem a mesma configuração efetiva; PS4 fica em H.264/SDR, enquanto PS5 mantém H.264, H.265 ou HDR conforme a escolha e a capacidade da TV.
- Se o NDL não inicializar, a sessão é interrompida com erro no log, em vez de avançar para uma transmissão sem decoder pronto.
- Adiciona testes executáveis do mapeamento para PS4, PS5 e TVs com NDL legado H.264-only. A compilação ARM e os testes automatizados validam o código, mas não medem FPS, latência ou sincronização em uma TV física.
