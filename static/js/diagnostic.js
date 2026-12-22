(() => {
  const form = document.querySelector('[data-diagnostic-form]');
  if (!form) return;
  const question = JSON.parse(document.getElementById('diagnostic-question').textContent);
  const context = form.querySelector('[data-diagnostic-context]');
  const heading = form.querySelector('[data-diagnostic-question]');
  const options = form.querySelector('[data-diagnostic-options]');
  if (['statements', 'pairs', 'numbers', 'words', 'letter_pairs'].includes(question.context_kind)) {
    renderContext(context, { ...question, instruction: question.instruction === question.question_text ? "" : question.instruction });
  } else if (question.instruction && question.instruction !== question.question_text && !question.data_table) {
    context.textContent = question.instruction;
  }
  renderCcatSpatialStimulus(heading, question);
  renderQuestionTable(heading, question);
  [...options.querySelectorAll('button')].forEach((button, index) => {
    renderCcatSpatialOption(button, question, button.value, index);
    button.querySelector(".option-key")?.remove();
  });
  const timer = document.querySelector('[data-diagnostic-timer]');
  const deadline = Date.now() + Number(timer.dataset.seconds) * 1000;
  let submitted = false;
  form.addEventListener('submit', () => { submitted = true; });
  function updateTimer() {
    const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
    timer.textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
    if (!seconds && !submitted) {
      submitted = true;
      form.requestSubmit(form.querySelector('[data-diagnostic-finish]'));
    }
  }
  updateTimer();
  setInterval(updateTimer, 250);
})();
