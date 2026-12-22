/* Sequential research battery. Only one task is issued; response timing is observational. */
(() => {
    const root = document.querySelector('[data-cognitive-battery]');
    if (!root) return;
    const start = root.querySelector('[data-battery-start]');
    if (!start) return;
    const intro = root.querySelector('[data-battery-intro]');
    const runner = root.querySelector('[data-battery-runner]');
    const question = root.querySelector('[data-battery-question]');
    const options = root.querySelector('[data-battery-options]');
    const status = root.querySelector('[data-battery-status]');
    const consent = root.querySelector('[data-battery-consent]');
    const csrf = root.querySelector('input[name=csrfmiddlewaretoken]').value;
    let state, deadline, shownAt, revealTimer, timer, busy = false, interrupted = false;

    async function request(url, data) {
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 20000);
        try {
            const response = await fetch(url, {
                method: 'POST', credentials: 'same-origin', signal: controller.signal,
                headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
                body: JSON.stringify(data),
            });
            const body = await response.json().catch(() => ({}));
            if (!response.ok) throw new Error(body.detail || 'Could not save your response. Please try again.');
            return body;
        } finally {
            clearTimeout(timeout);
        }
    }
    function button(label, fn, secondary = false) {
        const element = document.createElement('button');
        element.type='button'; element.className=secondary?'button-secondary':'button'; element.textContent=label;
        element.onclick=fn; options.append(element); return element;
    }
    function diagramDescription(spec) {
        if (spec.shape !== 'symbol_box') return 'Diagram';
        return spec.marks.map(mark => `${mark.filled ? 'filled' : 'outline'} ${mark.shape} at ${mark.position.replaceAll('_',' ')}`).join('; ');
    }
    function tick() {
        const left=Math.max(0,Math.ceil((deadline-performance.now())/1000));
        root.querySelector('[data-battery-time]').textContent=`${Math.floor(left/60)}:${String(left%60).padStart(2,'0')} remaining`;
        if (!left && !busy) void advance('refresh');
    }
    function display(next) {
        clearTimeout(revealTimer);
        state=next;
        intro.hidden=true;
        const withdraw=root.querySelector("[data-pilot-withdraw]");
        if (withdraw) {withdraw.hidden=false; root.querySelector("[data-pilot-code]").textContent=state.id;}
        if (state.status!=='active') {
            clearInterval(timer); runner.hidden=true;
            status.textContent=state.status==='expired'?'Time has ended. Your saved responses have been received.':'Thank you. Your responses have been received.';
            return;
        }
        runner.hidden=false;
        deadline=performance.now()+Math.max(0,Date.parse(state.deadline)-Date.parse(state.server_now));
        const step=state.step;
        root.querySelector('[data-battery-domain]').textContent=step.domain;
        root.querySelector('[data-battery-progress]').textContent=`${state.answered} of ${state.total} questions answered`;
        question.textContent=step.question;
        options.replaceChildren();
        root.querySelector('[data-battery-study]').textContent=step.phase==='study'?step.study:'';
        root.querySelector('[data-battery-skip]').hidden=step.kind==='lesson'||step.phase==='study';
        const visual={context_kind:step.stimulus?.length?'ccat_spatial':'generic',spatial_stimulus:step.stimulus||[],spatial_stimulus_layout:step.stimulus_layout||'sequence',option_visuals:step.option_visuals||[],options:step.options||[]};
        renderCcatSpatialStimulus(question,visual);
        question.parentElement.querySelectorAll('.ccat-spatial-stimulus-cell').forEach((cell,index)=>{
            const spec=visual.spatial_stimulus[index];
            if (spec) {cell.setAttribute('role','img');cell.setAttribute('aria-label',diagramDescription(spec));}
        });
        if (step.phase==='study') {
            const ms=Math.max(0,Date.parse(step.reveal_at)-Date.parse(state.server_now));
            // Hide the study stimulus locally at the deadline even if the network is delayed.
            revealTimer=setTimeout(()=>{root.querySelector('[data-battery-study]').textContent=''; void advance('refresh');},ms);
            status.textContent='Study the display. The response choices appear automatically.';
        } else if (step.kind==='lesson') {
            button('Continue to the next task',()=>advance('continue'));
            status.textContent='Read the lesson before continuing.';
        } else {
            step.options.forEach((label,index)=>{
                const option=button(label,()=>advance('answer',label),true);
                if (step.option_visuals?.length) {
                    option.replaceChildren(); renderCcatSpatialOption(option,visual,label,index);
                    option.setAttribute("aria-label", `Option ${index+1}: ${diagramDescription(step.option_visuals[index])}`);
                }
            });
            status.textContent='Select one answer to continue.';
        }
        shownAt=performance.now(); interrupted=false; question.focus(); tick();
    }
    async function advance(action, answer) {
        if (busy||!state||state.status!=='active') return;
        busy=true;
        options.querySelectorAll('button').forEach(el=>el.disabled=true);
        try {
            const result=await request(state.url,{action,index:state.step?.index,answer,response_ms:Math.max(0,Math.round(performance.now()-shownAt)),interrupted});
            display(result);
        } catch(error) {
            status.textContent=error.message;
            options.querySelectorAll('button').forEach(el=>el.disabled=false);
            if (action==='refresh'&&state.step?.phase==='study') button('Retry loading response',()=>advance('refresh'),true);
        } finally {busy=false;}
    }
    start.addEventListener('click',async()=>{
        if (!consent.checked) {status.textContent='Please confirm your consent to continue.';return;}
        const adult=root.querySelector('[data-battery-adult]');
        if (adult&&!adult.checked) {status.textContent='This study is open to adults aged 18 or over.';return;}
        start.disabled=true;
        const background={};
        root.querySelectorAll('[data-background]').forEach(field=>background[field.name]=field.value);
        try {const result=await request(root.dataset.startUrl,{consent:true,adult:adult?.checked||false,background,benchmark_consent:root.querySelector("[data-battery-benchmark]")?.checked===true}); display(result); clearInterval(timer); if (state.status==='active') timer=setInterval(tick,1000);}
        catch(error){status.textContent=error.message;start.disabled=false;}
    });
    root.querySelector('[data-battery-skip]').onclick=()=>advance('skip');
    root.querySelector('[data-battery-finish]').onclick=()=>{if(confirm('Finish now? Unanswered tasks will remain unanswered.'))void advance('finish');};
    document.addEventListener('visibilitychange',()=>{if(document.hidden)interrupted=true;});
    window.addEventListener('blur',()=>{interrupted=true;});
})();
