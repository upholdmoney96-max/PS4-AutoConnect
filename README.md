# PlayStation — Remote Play nativo para LG webOS

O **PlayStation** é um cliente Remote Play nativo para TVs LG webOS, derivado do projeto aberto Hotaru e integrado ao motor libchiaki/chiaki-ng. O pacote usa o identificador webOS `com.play.tv`, mantendo a identidade do aplicativo nas atualizações.

## O que está incluído

- Conexão Remote Play por rede local e pela PlayStation Network, usando os fluxos implementados no motor Chiaki.
- Descoberta de consoles na rede, lista de dispositivos vinculados à conta PSN e tentativa de conexão local antes da rota PSN quando disponível.
- Decodificação de vídeo pelo NDL DirectMedia da TV; áudio Opus convertido para PCM estéreo.
- Painel de transmissão com taxa recebida, perdas, recuperação FEC, descartes, ocupação da fila de vídeo, buffer NDL, intervalos entre frames, tempo de envio ao NDL e descartes UDP quando o sistema os informa.
- Perfis de transmissão, suavização configurável, controles de áudio com perfis e equalização opcional.
- Interface em português, navegação pelo controle da TV/controle de jogo e ícone próprio.

## Perfil recomendado para PS4 Pro e TV 4K de 60 Hz

O PS4 transmite em até 1080p no Remote Play; a TV pode ampliar a imagem para o painel 4K. O perfil equilibrado do app usa 1080p/60, H.264 e 15 Mbps. Há um perfil de maior banda de 20 Mbps. O PS4 usa H.264; não se força H.265/HDR em um console que não fornece esse formato.

A versão 3.6.0 limita a fila FIFO de vídeo a 24 buffers (aproximadamente 400 ms a 60 fps), mantendo a ordem de chegada e o mecanismo de referências do decoder. O diagnóstico mostra a ocupação dessa fila para identificar quando o processamento de vídeo está ficando para trás. O limite reduz o máximo de atraso que pode acumular quando o consumidor fica sobrecarregado; não aumenta a taxa de frames produzida pelo jogo e não substitui uma medição na TV.

## Compilação e instalação

A compilação oficial é executada pelo GitHub Actions em um runner Linux ARM64 com o SDK nativo do webOS. Ao finalizar:
1. Abra a execução em **Actions**.
2. Baixe o artefato `Play-native-webOS-3.6.0`.
3. Instale o arquivo `Play-3.6.0-arm.ipk` usando o webOS Dev Manager ou `ares-install`.

A TV precisa estar com Developer Mode ativo e a conexão de instalação configurada no computador. O IPK mantém o app ID `com.play.tv` para atualizar o mesmo aplicativo.

## Limites e validação

A compilação e os testes automatizados verificam a compilação nativa, os testes de comportamento do núcleo e o conteúdo do IPK. Eles não comprovam FPS estável, latência de controle ou qualidade de imagem em uma TV física. Esses resultados dependem do console, jogo, rede, firmware e decoder. O painel de diagnóstico ajuda a distinguir perdas de rede, fila de vídeo e tempo de processamento do NDL.

O Remote Play não é uma captura 4K do PS4. O cliente não cria frames que o jogo não renderizou; jogos com limite interno de 30 fps continuam oferecendo movimento de 30 fps, mesmo que a conexão e a saída da TV operem a 60 Hz.

## Segurança, código aberto e licenças

O projeto usa os mecanismos de autenticação da PlayStation Network implementados no Chiaki. Não contorna autenticação, não adivinha códigos de pareamento e não extrai credenciais privadas do console. Trate tokens PSN, arquivos de configuração e chaves de registro como segredos; não os publique.

O código-base Hotaru e a integração libchiaki/chiaki-ng mantêm suas respectivas licenças e avisos de terceiros. Consulte os arquivos `LICENSE` e `THIRD_PARTY_NOTICES.md` no código-fonte antes de redistribuir modificações.
