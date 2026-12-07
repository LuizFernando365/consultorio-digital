/* Ditado (ADR 0006): grava no navegador, o servidor local transcreve, o texto entra na Observação.
   O áudio fica só na memória da página e é descartado logo depois do envio. */
(function () {
  const botao = document.querySelector("[data-ditado]");
  if (!botao) return;
  const rotulo = botao.querySelector("[data-ditado-rotulo]");
  const estado = document.getElementById("ditado-estado");
  const campo = document.getElementById("observacao");
  let gravador = null, microfone = null, pedacos = [], inicio = 0, relogio = null;

  const avisar = (texto, erro = false) => {
    estado.textContent = texto;
    estado.classList.toggle("erro", erro);
  };
  // Ditar é usar o sistema: evita o bloqueio por inatividade enquanto ela fala.
  const marcarUso = () => document.dispatchEvent(new Event("consultorio:uso"));
  const tempo = () => {
    const s = Math.floor((Date.now() - inicio) / 1000);
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  };

  async function comecar() {
    try {
      microfone = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      avisar("Não consegui usar o microfone. Libere o acesso no navegador e tente de novo.", true);
      return;
    }
    pedacos = [];
    gravador = new MediaRecorder(microfone);
    gravador.ondataavailable = (e) => { if (e.data.size) pedacos.push(e.data); };
    gravador.onstop = enviar;
    gravador.start(1000);
    inicio = Date.now();
    botao.setAttribute("aria-pressed", "true");
    rotulo.textContent = "Parar";
    avisar("Gravando 0:00");
    relogio = setInterval(() => { avisar(`Gravando ${tempo()}`); marcarUso(); }, 1000);
  }

  function parar() {
    clearInterval(relogio);
    gravador.stop();
    microfone.getTracks().forEach((t) => t.stop()); // desliga o microfone (some o ícone do navegador)
    botao.setAttribute("aria-pressed", "false");
    rotulo.textContent = "Ditar";
  }

  function inserir(texto) {
    const antes = campo.value.replace(/\s+$/, "");
    campo.value = antes ? `${antes}\n\n${texto}` : texto;
    campo.focus();
    campo.setSelectionRange(campo.value.length, campo.value.length);
    campo.scrollTop = campo.scrollHeight;
  }

  async function enviar() {
    let audio = new Blob(pedacos, { type: gravador.mimeType || "audio/webm" });
    pedacos = [];
    botao.disabled = true;
    avisar("Transcrevendo… o áudio não sai deste computador.");
    const esperando = setInterval(marcarUso, 5000);
    try {
      const resposta = await fetch("/ditado", {
        method: "POST", body: audio, redirect: "manual",
        headers: { "Content-Type": audio.type },
      });
      if (resposta.type === "opaqueredirect") { // a sessão tinha acabado
        location.replace("/entrar?motivo=expirou");
        return;
      }
      const dados = await resposta.json();
      if (!resposta.ok) throw new Error(dados.erro);
      if (dados.texto) {
        inserir(dados.texto);
        avisar("Texto inserido. Revise antes de salvar.");
      } else {
        avisar("Não ouvi nenhuma fala. Tente de novo, mais perto do microfone.", true);
      }
    } catch (erro) {
      avisar(erro.message || "Falha ao transcrever. Tente de novo.", true);
    } finally {
      audio = null; // descarta o áudio da memória da página
      clearInterval(esperando);
      botao.disabled = false;
    }
  }

  botao.addEventListener("click", () => {
    if (gravador && gravador.state === "recording") parar();
    else comecar();
  });
})();
