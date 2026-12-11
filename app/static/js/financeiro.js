/* Financeiro (ADR 0018): saldo recalculado enquanto digita, salvamento ao sair do campo e o pop-up do lançamento. */
(function () {
  const VALOR = /^(\d{1,3}(\.\d{3})*(,\d{1,2})?|\d+(,\d{1,2})?)$/;

  // Mesmas regras do servidor (financeiro.ler_valor). Vazio ou inválido -> null.
  function lerCentavos(texto) {
    const limpo = (texto || "").replace("R$", "").replace(/\s/g, "");
    if (!VALOR.test(limpo)) return null;
    const [reais, centavos = ""] = limpo.replace(/\./g, "").split(",");
    return Number(reais) * 100 + Number(centavos.padEnd(2, "0") || 0);
  }

  function formatar(centavos) {
    const absoluto = Math.abs(centavos);
    const inteiro = Math.floor(absoluto / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    const texto = `R$ ${inteiro},${String(absoluto % 100).padStart(2, "0")}`;
    return centavos < 0 ? `−${texto}` : texto;
  }

  function soma(lista, ler) {
    return lista.reduce((total, el) => total + (ler(el) ?? 0), 0);
  }

  function recalcular() {
    let despesasMes = 0;
    document.querySelectorAll("[data-conta]").forEach((cartao) => {
      const entradas = soma([...cartao.querySelectorAll("[data-entrada]")], (el) => Number(el.dataset.entrada))
        + soma([...cartao.querySelectorAll("[data-receita]")], (el) => lerCentavos(el.value));
      const saidas = soma([...cartao.querySelectorAll("[data-saida]")], (el) => lerCentavos(el.value));
      const despesas = soma([...cartao.querySelectorAll("[data-despesa]")], (el) => lerCentavos(el.value));
      despesasMes += despesas;
      const subtotais = { entradas, saidas, despesas };
      cartao.querySelectorAll("[data-subtotal]").forEach((el) => { el.textContent = formatar(subtotais[el.dataset.subtotal]); });
      const total = cartao.dataset.temEntrada === "sim" ? entradas - saidas - despesas : despesas;
      const alvo = cartao.querySelector("[data-total]");
      alvo.textContent = formatar(total);
      alvo.classList.toggle("negativo", total < 0);
    });
    const totalMes = document.querySelector("[data-total-mes]");
    if (totalMes) totalMes.textContent = formatar(despesasMes);
  }

  function mostrarErro(linha, mensagem) {
    const erro = linha.querySelector(".erro-linha");
    erro.textContent = mensagem || "";
    linha.querySelectorAll("input").forEach((campo) => {
      if (mensagem) campo.setAttribute("aria-invalid", "true");
      else campo.removeAttribute("aria-invalid");
    });
  }

  async function salvar(campo) {
    const linha = campo.closest("[data-linha]");
    const campos = [...linha.querySelectorAll("[data-salvar]")];
    if (campos.every((c) => c.value === c.dataset.salvo)) return;
    const dados = new FormData();
    const nome = linha.querySelector(".campo-nome");
    if (nome) dados.append("nome", nome.value);
    dados.append("valor", linha.querySelector(".valor-linha").value);
    let resposta;
    try {
      resposta = await fetch(campo.dataset.salvar, { method: "POST", body: dados, redirect: "manual" });
    } catch {
      return mostrarErro(linha, "Não consegui salvar. Confira se o sistema está aberto.");
    }
    if (resposta.status === 204) {
      campos.forEach((c) => { c.dataset.salvo = c.value; });
      mostrarErro(linha, "");
      linha.classList.add("salvo");
      setTimeout(() => linha.classList.remove("salvo"), 1200);
    } else if (resposta.status === 422) {
      mostrarErro(linha, (await resposta.json()).erro);
    } else {
      location.reload(); // a senha expirou: a tela de login aparece
    }
  }

  document.addEventListener("input", (evento) => {
    const campo = evento.target;
    if (!campo.matches(".valor-linha")) return;
    const centavos = lerCentavos(campo.value);
    if (campo.dataset.transferencia && centavos !== null) {
      // O valor fixo aparece também na conta que recebe ("Inter"): acompanha na hora.
      document.querySelectorAll(`[data-espelho="${campo.dataset.transferencia}"]`).forEach((el) => {
        el.dataset.entrada = centavos;
        el.textContent = formatar(centavos);
      });
    }
    recalcular();
  });

  document.addEventListener("change", (evento) => {
    if (evento.target.matches("[data-salvar]")) salvar(evento.target);
  });

  document.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter" && evento.target.matches("[data-salvar]")) evento.target.blur();
  });

  // ---------- pop-up do lançamento (despesa ou entrada) ----------
  const dialogo = document.getElementById("dialogo-lancamento");
  if (!dialogo) return;
  const form = dialogo.querySelector("form");

  function abrir(botao, editar) {
    const d = botao.dataset;
    const nomeTipo = d.natureza === "entrada" ? "entrada" : "despesa";
    form.action = editar ? `/financeiro/lancamentos/${d.id}` : "/financeiro/lancamentos";
    form.conta_id.value = d.contaId || "";
    form.natureza.value = nomeTipo;
    form.nome.value = editar ? d.nome : "";
    form.valor.value = editar ? d.valor : "";
    form.descricao.value = editar ? d.descricao : "";
    form.querySelector(`[name=tipo][value=${editar ? d.tipo : "fixa"}]`).checked = true;
    dialogo.querySelector("[data-titulo]").textContent = `${editar ? "Editar" : "Adicionar"} ${nomeTipo}`;
    dialogo.querySelector("[data-rotulo-nome]").textContent = `Nome da ${nomeTipo}`;
    dialogo.querySelector("[data-conta-nome]").textContent = `Conta ${d.contaNome}`;
    form.querySelectorAll(".erro").forEach((el) => el.remove());
    form.querySelectorAll("[aria-invalid]").forEach((el) => el.removeAttribute("aria-invalid"));
    dialogo.showModal();
    form.nome.focus();
  }

  document.addEventListener("click", (evento) => {
    const botao = evento.target.closest("[data-adicionar], [data-editar]");
    if (botao) abrir(botao, botao.matches("[data-editar]"));
    if (evento.target.closest("[data-fechar]")) dialogo.close();
  });

  if (dialogo.hasAttribute("data-abrir")) dialogo.showModal(); // voltou do servidor com erro
})();
