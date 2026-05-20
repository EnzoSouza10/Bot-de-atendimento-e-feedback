# Bot Loja, Feedback e Suporte

Bot profissional em Python para Discord com paineis em Components v2, tickets, loja, feedback, transcripts e atualizacao automatica dos paineis.

## Como configurar

1. Instale as dependencias:

```bash
pip install -r requirements.txt
```

2. Copie `.env.example` para `.env` e preencha token, ids dos canais, categoria, cargo da equipe e banners.

3. Rode o bot:

```bash
python bot.py
```

## Recursos

- Painel de atendimento com `discord.ui.LayoutView`, `Container`, `MediaGallery` e `TextDisplay`.
- Painel de loja com catalogo, Pix e criacao de ticket de compra.
- Painel de feedback com modal e envio para o canal configurado.
- Tickets privados com permissao para cliente e equipe.
- Fechamento de ticket com transcript enviado para o canal configurado.
- Atualizacao automatica dos paineis no intervalo definido por `UPDATE_INTERVAL_MINUTES`.
- Comando `/atualizar-paineis` para administradores.
- Comando `/ticket` para abrir atendimento manualmente.

## Permissoes necessarias

O bot precisa de permissoes para gerenciar canais, enviar mensagens, ler historico, anexar arquivos e usar comandos de aplicativo.
