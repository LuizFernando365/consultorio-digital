# 0003 — Visual e telas do v1 (painel, pacientes, nova sessão)

**Data:** 2026-12-06 · **Status:** aceita

## Contexto
Base visual: esboço da usuária (menu lateral, cartões de números, "Para hoje" e calendário)
e uma referência de painel (cartões brancos arredondados, menu em pílula com item ativo em círculo cheio).
Paleta do Resort Terapias: verde petróleo, dourado e branco.

## Decisões
- **Pico CSS + `estilo.css` próprio.** O Pico cuida de formulários e tabelas; as cores e formas da
  identidade são ajustadas pelas variáveis `--pico-*` e por classes próprias.
- **Tudo local, sem internet.** Pico, HTMX e a fonte DM Sans ficam em `app/static/` (nada de CDN):
  o sistema roda offline e nenhuma visita do navegador sai do computador.
- **Tela cabe na janela** (1366×768 como alvo): a rolagem fica dentro dos cartões.
- **Painel só com dados reais.** Do esboço, dois cartões não têm dados no sistema e foram trocados:
  - "Saldo" → não há financeiro no v1. No lugar: pacientes ativos, atendidos e sessões do mês.
  - "Para hoje" com horários → a agenda está fora do v1 e a sessão não tem hora (ADR 0002).
    No lugar: sessões do dia escolhido no calendário (padrão: hoje).
- **Comparação justa entre meses:** o mês atual (1 a N) é comparado com os dias 1 a N do mês anterior.
- **Painel "Sem sessão há mais de 30 dias"** (ativos) e **gráfico de sessões por semana** (8 semanas)
  ocupam o espaço da esquerda com informação útil para acompanhar pacientes e volume de trabalho.
- **Cadastro de paciente** mostra nomes parecidos enquanto se digita (evita duplicidade) e os
  cadastrados recentemente (agiliza a migração das fichas do papel).
- **Nova sessão** mostra as últimas sessões do paciente escolhido, para lembrar o contexto.

## Ficou para depois
- Botão de ditado (Whisper), login/sair e configurações: entram no menu quando existirem.
- Saldo e agenda com horários: exigem mudanças no modelo de dados e no escopo do v1.
