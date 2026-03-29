const state = {
  config: null,
  selectedWorkloadId: null,
  selectedPresetId: null,
  selectedBudgetBytes: null,
  selectedMode: "frozen",
  activeArtifact: null,
  latestLocalArtifact: null,
  currentStep: 0,
  replayTargetStep: 0,
  playTimer: null,
  isRunningLocalReplay: false,
  lastRunMessage: "Load a replay to begin.",
  artifactCache: new Map(),
};

const SCREEN_IDS = ["live-screen", "timeline-screen", "proof-screen"];

async function getJson(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const payload = await response.json().catch(() => ({ error: `Request failed: ${response.status}` }));
    throw new Error(payload.error || `Request failed: ${response.status}`);
  }
  return response.json();
}

function bytesLabel(value) {
  if (value >= 1024 * 1024) {
    return `${(value / (1024 * 1024)).toFixed(2)} MiB`;
  }
  if (value >= 1024) {
    return `${(value / 1024).toFixed(value % 1024 === 0 ? 0 : 1)} KiB`;
  }
  return `${value} B`;
}

function countLabel(value) {
  return new Intl.NumberFormat().format(value);
}

function multiplierLabel(value) {
  const numericValue = Number(value);
  if (!Number.isFinite(numericValue)) {
    return "Not available";
  }
  return `${numericValue.toFixed(3)}x`;
}

function replayCapacityEstimate(fullRun) {
  const directValue = fullRun?.effective_capacity_proxy;
  if (Number.isFinite(Number(directValue))) {
    return Number(directValue);
  }
  const legacyValue = fullRun?.compression_factor;
  if (Number.isFinite(Number(legacyValue))) {
    return Number(legacyValue);
  }
  return null;
}

function presetSummaryText(preset) {
  if (!preset) return "";
  const rawStep = preset.raw_failure_step ? `RAW fails at step ${countLabel(preset.raw_failure_step)}` : "RAW completes";
  const ramlabStep = preset.ramlab_failure_step
    ? `RAMLab fails at step ${countLabel(preset.ramlab_failure_step)}`
    : "RAMLab completes";
  return `${preset.description} ${rawStep}. ${ramlabStep}.`;
}

function statusClass(kind) {
  return {
    idle: "status-neutral",
    ready: "status-neutral",
    running: "status-warn",
    completed: "status-good",
    fits: "status-good",
    overflowed: "status-bad",
    failed: "status-bad",
  }[kind] || "status-neutral";
}

function outcomeClass(kind) {
  if (kind.includes("RAMLab")) return "status-good";
  if (kind.includes("Both failed")) return "status-bad";
  if (kind.includes("Both fit")) return "status-neutral";
  return "status-warn";
}

function findFailureStep(system, budgetBytes) {
  const failedRow = system.timeline.find((row) => row.resident_bytes > budgetBytes);
  return failedRow ? failedRow.step : null;
}

function safeRowForBudget(system, budgetBytes, currentStep) {
  const failureStep = findFailureStep(system, budgetBytes);
  if (currentStep <= 0) {
    return { row: null, failureStep, safeStep: 0 };
  }
  const safeStep = failureStep ? Math.min(currentStep, failureStep - 1) : Math.min(currentStep, system.timeline.length);
  if (safeStep <= 0) {
    return { row: null, failureStep, safeStep: 0 };
  }
  return {
    row: system.timeline[safeStep - 1],
    failureStep,
    safeStep,
  };
}

function evaluateSystem(system, budgetBytes, currentStep) {
  const { row, failureStep, safeStep } = safeRowForBudget(system, budgetBytes, currentStep);
  const totalOperations = system.timeline.length;
  let phase = "ready";
  if (currentStep <= 0) {
    phase = "ready";
  } else if (failureStep && currentStep >= failureStep) {
    phase = "overflowed";
  } else if (currentStep >= totalOperations) {
    phase = "completed";
  } else {
    phase = "running";
  }

  return {
    phase,
    fits: failureStep === null,
    failureStep,
    operationsCompleted: safeStep,
    totalOperations,
    readsServed: row ? row.reads_served_cumulative : 0,
    writesServed: row ? row.writes_served_cumulative : 0,
    bytesTouched: row ? row.bytes_touched_cumulative : 0,
    materializations: row ? row.materializations_cumulative : 0,
    promotions: row ? row.promotions_cumulative : 0,
    stagedMoves: row ? row.staged_moves_cumulative : 0,
    residentBytes: row ? row.resident_bytes : 0,
    compressedResidentBytes: row ? row.compressed_resident_bytes : 0,
    metadataBytes: row ? row.metadata_bytes : 0,
    localChunkCount: row ? row.local_chunk_count : 0,
    effectiveCapacityProxy: replayCapacityEstimate(system.full_run),
    rawPoolBytes: system.raw_pool_bytes,
  };
}

function verdictForBudget(artifact, budgetBytes) {
  const rawFailure = findFailureStep(artifact.systems.raw, budgetBytes);
  const ramlabFailure = findFailureStep(artifact.systems.ramlab, budgetBytes);

  if (rawFailure === null && ramlabFailure === null) {
    return {
      title: "Both fit",
      body: "Both RAW and RAMLab complete the full replay under this budget.",
    };
  }
  if (rawFailure !== null && ramlabFailure === null) {
    return {
      title: "RAW failed first",
      body: `RAW runs out of room at step ${countLabel(rawFailure)}. RAMLab completes the full replay under the same budget.`,
    };
  }
  if (rawFailure === null && ramlabFailure !== null) {
    return {
      title: "RAMLab failed first",
      body: `RAMLab runs out of room at step ${countLabel(ramlabFailure)} while RAW still fits under this budget.`,
    };
  }
  if (rawFailure === ramlabFailure) {
    return {
      title: "Both failed at the same step",
      body: `RAW and RAMLab both hit the budget at step ${countLabel(rawFailure)}.`,
    };
  }
  if (rawFailure < ramlabFailure) {
    return {
      title: "RAMLab survived longer",
      body: `RAW fails at step ${countLabel(rawFailure)}. RAMLab keeps going until step ${countLabel(ramlabFailure)}.`,
    };
  }
  return {
    title: "RAW survived longer",
    body: `RAMLab fails at step ${countLabel(ramlabFailure)}. RAW keeps going until step ${countLabel(rawFailure)}.`,
  };
}

function replayLimitForBudget(artifact, budgetBytes) {
  const rawFailure = findFailureStep(artifact.systems.raw, budgetBytes);
  const ramlabFailure = findFailureStep(artifact.systems.ramlab, budgetBytes);
  return Math.max(
    rawFailure || artifact.systems.raw.timeline.length,
    ramlabFailure || artifact.systems.ramlab.timeline.length
  );
}

function presetById(artifact, presetId) {
  return artifact.budget_presets.find((preset) => preset.id === presetId) || null;
}

function currentArtifact() {
  return state.activeArtifact;
}

function currentBudgetBytes() {
  return Number(state.selectedBudgetBytes || 0);
}

function setActiveScreen(screenId) {
  SCREEN_IDS.forEach((id) => {
    const screen = document.getElementById(id);
    const button = document.querySelector(`[data-screen="${id}"]`);
    const active = id === screenId;
    screen.hidden = !active;
    screen.classList.toggle("screen-active", active);
    button.classList.toggle("active", active);
  });
}

function stopPlayback() {
  if (state.playTimer) {
    clearTimeout(state.playTimer);
    state.playTimer = null;
  }
}

function startPlayback() {
  const artifact = currentArtifact();
  if (!artifact) return;
  stopPlayback();
  const maxStep = replayLimitForBudget(artifact, currentBudgetBytes());
  state.replayTargetStep = maxStep;
  const stepJump = Math.max(1, Math.ceil(maxStep / 160));
  const tick = () => {
    if (state.currentStep >= maxStep) {
      stopPlayback();
      renderAll();
      return;
    }
    state.currentStep = Math.min(maxStep, state.currentStep + stepJump);
    renderAll();
    state.playTimer = setTimeout(tick, 50);
  };
  tick();
}

function resetPlayback() {
  stopPlayback();
  state.currentStep = 0;
  const artifact = currentArtifact();
  state.replayTargetStep = artifact ? replayLimitForBudget(artifact, currentBudgetBytes()) : 0;
  renderAll();
}

function showFinalOutcome() {
  stopPlayback();
  const artifact = currentArtifact();
  state.replayTargetStep = artifact ? replayLimitForBudget(artifact, currentBudgetBytes()) : 0;
  state.currentStep = state.replayTargetStep;
  renderAll();
}

function applyPreset(presetId) {
  const artifact = currentArtifact();
  if (!artifact) return;
  const preset = presetById(artifact, presetId);
  if (!preset) return;
  state.selectedPresetId = presetId;
  state.selectedBudgetBytes = preset.budget_bytes;
  showFinalOutcome();
}

function setBudgetFromSlider(value) {
  state.selectedBudgetBytes = Number(value);
  const artifact = currentArtifact();
  if (!artifact) return;
  const matchingPreset = artifact.budget_presets.find((preset) => preset.budget_bytes === state.selectedBudgetBytes);
  state.selectedPresetId = matchingPreset ? matchingPreset.id : "custom";
  showFinalOutcome();
}

function renderControls() {
  const config = state.config;
  const artifact = currentArtifact();
  const workloadCards = document.getElementById("workload-cards");
  workloadCards.innerHTML = config.workloads
    .map(
      (workload) =>
        `
        <button class="workload-card ${workload.id === state.selectedWorkloadId ? "workload-card-active" : ""}" data-workload="${workload.id}">
          <strong>${workload.label}</strong>
          <span>${countLabel(workload.operation_count)} replay steps</span>
          <small>Easy, crossover, and hard cases included</small>
        </button>
      `
    )
    .join("");
  workloadCards.querySelectorAll("[data-workload]").forEach((button) => {
    button.addEventListener("click", async () => {
      await switchWorkload(button.dataset.workload);
    });
  });

  const modeToggle = document.getElementById("mode-toggle");
  modeToggle.innerHTML = config.available_modes
    .map(
      (mode) => `
        <button class="segment ${mode.id === state.selectedMode ? "segment-active" : ""}" data-mode="${mode.id}">
          ${mode.label}
        </button>
      `
    )
    .join("");
  modeToggle.querySelectorAll("[data-mode]").forEach((button) => {
    button.addEventListener("click", () => {
      switchMode(button.dataset.mode);
    });
  });

  const presetButtons = document.getElementById("preset-buttons");
  presetButtons.innerHTML = artifact.budget_presets
    .map(
      (preset) => `
        <button class="preset-button ${preset.id === state.selectedPresetId ? "preset-active" : ""}" data-preset="${preset.id}">
          <span>${preset.label}</span>
          <small>${bytesLabel(preset.budget_bytes)}</small>
        </button>
      `
    )
    .join("");
  presetButtons.querySelectorAll("[data-preset]").forEach((button) => {
    button.addEventListener("click", () => {
      applyPreset(button.dataset.preset);
    });
  });

  const slider = document.getElementById("budget-slider");
  slider.min = artifact.budget_slider.min_bytes;
  slider.max = artifact.budget_slider.max_bytes;
  slider.step = artifact.budget_slider.step_bytes;
  slider.value = String(state.selectedBudgetBytes);
  slider.oninput = (event) => {
    setBudgetFromSlider(event.target.value);
  };

  const budgetReadout = document.getElementById("budget-readout");
  const preset = presetById(artifact, state.selectedPresetId);
  budgetReadout.textContent = preset
    ? `${bytesLabel(state.selectedBudgetBytes)} · ${preset.label}`
    : `${bytesLabel(state.selectedBudgetBytes)} · Custom`;
  document.getElementById("preset-description").textContent = presetSummaryText(preset);

  const runButton = document.getElementById("run-button");
  runButton.textContent = state.selectedMode === "frozen" ? "Replay from start" : "Rerun on this machine";
  runButton.disabled = state.isRunningLocalReplay;

  const playToggle = document.getElementById("play-toggle");
  playToggle.disabled = !artifact;
  playToggle.textContent = state.playTimer ? "Pause replay" : "Replay from start";

  document.getElementById("mode-status").textContent =
    state.selectedMode === "frozen"
      ? "Using accepted frozen artifacts"
      : state.latestLocalArtifact
      ? "Showing results from your most recent local rerun."
      : "No local rerun saved for this workload yet";

  document.getElementById("run-message").textContent = state.lastRunMessage;
}

function renderComparisonCards() {
  const artifact = currentArtifact();
  const budgetBytes = currentBudgetBytes();
  const rawView = evaluateSystem(artifact.systems.raw, budgetBytes, state.currentStep);
  const ramlabView = evaluateSystem(artifact.systems.ramlab, budgetBytes, state.currentStep);

  document.getElementById("raw-state").className = `status-pill ${statusClass(rawView.phase)}`;
  document.getElementById("raw-state").textContent = cardStateLabel(rawView);
  document.getElementById("ramlab-state").className = `status-pill ${statusClass(ramlabView.phase)}`;
  document.getElementById("ramlab-state").textContent = cardStateLabel(ramlabView);

  document.getElementById("raw-metrics").innerHTML = metricsMarkup(rawView, artifact.workload_label, budgetBytes, false);
  document.getElementById("ramlab-metrics").innerHTML = metricsMarkup(ramlabView, artifact.workload_label, budgetBytes, true);
}

function cardStateLabel(view) {
  if (view.phase === "ready") return "Ready";
  if (view.phase === "running") return "Running";
  if (view.phase === "completed") return "Fits";
  if (view.phase === "overflowed") return view.failureStep ? `Overflow at step ${countLabel(view.failureStep)}` : "Overflowed";
  return "Status unknown";
}

function metricsMarkup(view, workloadLabel, budgetBytes, isRamlab) {
  const items = [
    ["Workload", workloadLabel],
    ["Budget", bytesLabel(budgetBytes)],
    ["Fits?", view.fits ? "Yes" : "No"],
    ["Operations completed", `${countLabel(view.operationsCompleted)} / ${countLabel(view.totalOperations)}`],
    ["Failure step", view.failureStep ? countLabel(view.failureStep) : "Did not fail"],
    ["Reads served", countLabel(view.readsServed)],
    ["Writes served", countLabel(view.writesServed)],
    ["Bytes touched", bytesLabel(view.bytesTouched)],
    ["Materializations", countLabel(view.materializations)],
    ["Promotions", countLabel(view.promotions)],
    ["Compression factor (replay)", multiplierLabel(view.effectiveCapacityProxy)],
  ];

  if (isRamlab) {
    items.splice(8, 0, ["Active compressed memory", bytesLabel(view.compressedResidentBytes)]);
    items.splice(9, 0, ["Metadata size", bytesLabel(view.metadataBytes)]);
    items.splice(10, 0, ["Staged moves", countLabel(view.stagedMoves)]);
  }

  return items
    .map(
      ([label, value]) => `
        <div>
          <dt>${label}</dt>
          <dd>${value}</dd>
        </div>
      `
    )
    .join("");
}

function renderVerdict() {
  const artifact = currentArtifact();
  const verdict = verdictForBudget(artifact, currentBudgetBytes());
  document.getElementById("verdict-text").textContent = verdict.body;

  const casePill = document.getElementById("case-pill");
  casePill.className = `case-pill ${outcomeClass(verdict.title)}`;
  casePill.textContent = verdict.title;

  const maxStep = replayLimitForBudget(artifact, currentBudgetBytes());
  const currentStep = Math.min(state.currentStep, maxStep);
  document.getElementById("replay-progress").innerHTML = `
    <span>Current step: ${countLabel(currentStep)} / ${countLabel(maxStep)}</span>
    <span>Budget: ${bytesLabel(currentBudgetBytes())}</span>
    <span>Replay source: ${state.selectedMode === "frozen" ? "Accepted frozen artifact" : "Local rerun"}</span>
  `;
}

function renderTimeline() {
  const artifact = currentArtifact();
  const budgetBytes = currentBudgetBytes();
  const rawView = evaluateSystem(artifact.systems.raw, budgetBytes, state.currentStep);
  const ramlabView = evaluateSystem(artifact.systems.ramlab, budgetBytes, state.currentStep);
  const maxStep = replayLimitForBudget(artifact, budgetBytes);
  const currentStep = Math.min(state.currentStep, maxStep);
  const pressure = buildPressureSummary(rawView, ramlabView, budgetBytes);

  document.getElementById("timeline-summary").textContent =
    `Step through ${artifact.workload_label} under a ${bytesLabel(budgetBytes)} budget. ` +
    `RAW and RAMLab follow the same operation order.`;
  document.getElementById("pressure-text").textContent = pressure;

  const slider = document.getElementById("timeline-slider");
  slider.disabled = !artifact;
  slider.min = 0;
  slider.max = String(maxStep);
  slider.value = String(currentStep);
  slider.oninput = (event) => {
    stopPlayback();
    state.currentStep = Number(event.target.value);
    renderAll();
  };

  document.getElementById("timeline-step-readout").textContent = `Step ${countLabel(currentStep)} / ${countLabel(maxStep)}`;

  const playButton = document.getElementById("timeline-play");
  playButton.disabled = !artifact;
  playButton.textContent = state.playTimer ? "Pause" : "Play";

  document.getElementById("timeline-reset").disabled = !artifact;

  document.getElementById("timeline-chart").innerHTML = buildTimelineChart(artifact, budgetBytes, currentStep);
  document.getElementById("event-list").innerHTML = buildEventList(artifact, budgetBytes, currentStep);
}

function buildPressureSummary(rawView, ramlabView, budgetBytes) {
  const rawRatio = budgetBytes > 0 ? rawView.residentBytes / budgetBytes : 0;
  const ramlabRatio = budgetBytes > 0 ? ramlabView.residentBytes / budgetBytes : 0;

  if (rawView.phase === "overflowed" && ramlabView.phase !== "overflowed") {
    return "RAW is already over the budget, while RAMLab is still serving operations inside it.";
  }
  if (rawView.phase === "overflowed" && ramlabView.phase === "overflowed") {
    return "Both systems are now over the budget. The timeline shows which one failed first.";
  }
  const hotterRatio = Math.max(rawRatio, ramlabRatio);
  if (hotterRatio >= 0.95) {
    return "Pressure is near the budget limit right now.";
  }
  if (hotterRatio >= 0.7) {
    return "Pressure is rising, but at least one system still has some room left.";
  }
  return "Both systems are still comfortably below the current budget at this point.";
}

function buildEventList(artifact, budgetBytes, currentStep) {
  const rawFailure = findFailureStep(artifact.systems.raw, budgetBytes);
  const ramlabFailure = findFailureStep(artifact.systems.ramlab, budgetBytes);
  const current = countLabel(Math.min(currentStep, replayLimitForBudget(artifact, budgetBytes)));

  const items = [
    `<li>Current replay step: <strong>${current}</strong>.</li>`,
    rawFailure
      ? `<li>RAW first goes over budget at step <strong>${countLabel(rawFailure)}</strong>.</li>`
      : "<li>RAW never goes over budget in this replay.</li>",
    ramlabFailure
      ? `<li>RAMLab first goes over budget at step <strong>${countLabel(ramlabFailure)}</strong>.</li>`
      : "<li>RAMLab completes the full replay under this budget.</li>",
    `<li>RAMLab active compressed memory at the current step: <strong>${bytesLabel(
      evaluateSystem(artifact.systems.ramlab, budgetBytes, currentStep).compressedResidentBytes
    )}</strong>.</li>`,
  ];
  return items.join("");
}

function buildTimelineChart(artifact, budgetBytes, currentStep) {
  const rawTimeline = artifact.systems.raw.timeline;
  const ramlabTimeline = artifact.systems.ramlab.timeline;
  const maxStep = replayLimitForBudget(artifact, budgetBytes);
  const width = 920;
  const height = 280;
  const padding = 28;
  const chartWidth = width - padding * 2;
  const chartHeight = height - padding * 2;
  const maxResident = Math.max(
    budgetBytes,
    ...rawTimeline.slice(0, maxStep).map((row) => row.resident_bytes),
    ...ramlabTimeline.slice(0, maxStep).map((row) => row.resident_bytes)
  );

  const x = (step) => padding + ((step - 1) / Math.max(maxStep - 1, 1)) * chartWidth;
  const y = (value) => height - padding - (value / Math.max(maxResident, 1)) * chartHeight;

  const buildLine = (timeline, key) =>
    timeline
      .slice(0, maxStep)
      .map((row) => `${x(row.step)},${y(row[key])}`)
      .join(" ");

  const rawLine = buildLine(rawTimeline, "resident_bytes");
  const ramlabLine = buildLine(ramlabTimeline, "resident_bytes");
  const compressedArea = [
    `${padding},${height - padding}`,
    ...ramlabTimeline
      .slice(0, maxStep)
      .map((row) => `${x(row.step)},${y(row.compressed_resident_bytes)}`),
    `${padding + chartWidth},${height - padding}`,
  ].join(" ");

  const budgetY = y(budgetBytes);
  const pointerX = x(Math.max(1, currentStep));
  const rawFailure = findFailureStep(artifact.systems.raw, budgetBytes);
  const ramlabFailure = findFailureStep(artifact.systems.ramlab, budgetBytes);

  return `
    <svg viewBox="0 0 ${width} ${height}" class="chart-svg" role="img" aria-label="Replay timeline chart">
      <rect x="0" y="0" width="${width}" height="${height}" rx="24" ry="24" class="chart-bg"></rect>
      <polygon points="${compressedArea}" class="chart-compressed-fill"></polygon>
      <line x1="${padding}" y1="${budgetY}" x2="${padding + chartWidth}" y2="${budgetY}" class="chart-budget-line"></line>
      <polyline points="${rawLine}" class="chart-line chart-line-raw"></polyline>
      <polyline points="${ramlabLine}" class="chart-line chart-line-ramlab"></polyline>
      <line x1="${pointerX}" y1="${padding / 2}" x2="${pointerX}" y2="${height - padding / 2}" class="chart-pointer"></line>
      ${buildFailureMarker(rawFailure, "RAW", x, y, height, artifact.systems.raw.timeline)}
      ${buildFailureMarker(ramlabFailure, "RAMLab", x, y, height, artifact.systems.ramlab.timeline)}
      <text x="${padding}" y="${padding - 8}" class="chart-label">Active memory over time</text>
      <text x="${padding + 4}" y="${budgetY - 6}" class="chart-budget-label">Budget</text>
      <g class="chart-legend">
        <circle cx="${padding + 24}" cy="${height - 12}" r="5" class="legend-dot legend-raw"></circle>
        <text x="${padding + 36}" y="${height - 8}" class="chart-label">RAW active memory</text>
        <circle cx="${padding + 214}" cy="${height - 12}" r="5" class="legend-dot legend-ramlab"></circle>
        <text x="${padding + 226}" y="${height - 8}" class="chart-label">RAMLab active memory</text>
        <rect x="${padding + 440}" y="${height - 18}" width="12" height="12" class="legend-box"></rect>
        <text x="${padding + 460}" y="${height - 8}" class="chart-label">RAMLab active compressed memory</text>
      </g>
    </svg>
  `;
}

function buildFailureMarker(failureStep, label, x, y, height, timeline) {
  if (!failureStep) {
    return "";
  }
  const row = timeline[failureStep - 1];
  const markerX = x(failureStep);
  const markerY = y(row.resident_bytes);
  const textY = Math.min(height - 28, markerY + 22);
  return `
    <circle cx="${markerX}" cy="${markerY}" r="5" class="chart-failure-marker"></circle>
    <text x="${markerX + 8}" y="${textY}" class="chart-failure-label">${label} overflow</text>
  `;
}

function renderProof() {
  const artifact = currentArtifact();
  document.getElementById("proof-claim").textContent = artifact.what_this_demo_proves;
  document.getElementById("proof-limit").textContent = artifact.what_this_demo_does_not_prove;
  document.getElementById("proof-command").textContent = artifact.build_command;

  const quickLinks = document.getElementById("proof-quick-links");
  quickLinks.innerHTML = "";
  prioritizedProofFiles(artifact.proof_files).forEach((file) => {
    const link = document.createElement("a");
    link.className = "ghost-button";
    link.href = `/api/file?path=${encodeURIComponent(file.path)}`;
    link.target = "_blank";
    link.rel = "noreferrer";
    link.textContent = file.label;
    quickLinks.appendChild(link);
  });

  const container = document.getElementById("proof-files");
  const template = document.getElementById("proof-card-template");
  container.innerHTML = "";
  artifact.proof_files.forEach((file) => {
    const node = template.content.cloneNode(true);
    const article = node.querySelector(".proof-card");
    node.querySelector(".proof-label").textContent = file.label;
    node.querySelector(".proof-path").textContent = file.path;
    node.querySelector(".proof-open").href = `/api/file?path=${encodeURIComponent(file.path)}`;
    node.querySelector(".proof-copy").addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(file.path);
        node.querySelector(".proof-copy").textContent = "Copied";
        setTimeout(() => {
          node.querySelector(".proof-copy").textContent = "Copy path";
        }, 1200);
      } catch (_error) {
        article.classList.add("proof-copy-failed");
      }
    });
    container.appendChild(node);
  });
}

function prioritizedProofFiles(files) {
  const priorities = [
    "Local replay build log",
    "Local replay artifact",
    "Frozen replay artifact",
    "Frozen replay manifest",
    "Exp70 report",
  ];
  const picked = [];
  priorities.forEach((label) => {
    const file = files.find((item) => item.label === label);
    if (file) {
      picked.push(file);
    }
  });
  return picked;
}

function renderAll() {
  if (!state.config || !currentArtifact()) {
    return;
  }
  renderControls();
  renderVerdict();
  renderComparisonCards();
  renderTimeline();
  renderProof();
}

async function loadFrozenArtifact(workloadId) {
  if (state.artifactCache.has(workloadId)) {
    return state.artifactCache.get(workloadId);
  }
  const artifact = await getJson(`/api/workload?workload_id=${encodeURIComponent(workloadId)}`);
  state.artifactCache.set(workloadId, artifact);
  return artifact;
}

async function loadLatestLocalArtifact(workloadId) {
  const payload = await getJson(`/api/runtime/latest?workload_id=${encodeURIComponent(workloadId)}`);
  return payload.exists ? payload.artifact : null;
}

async function switchWorkload(workloadId) {
  stopPlayback();
  state.selectedWorkloadId = workloadId;
  const frozenArtifact = await loadFrozenArtifact(workloadId);
  state.latestLocalArtifact = await loadLatestLocalArtifact(workloadId);
  state.activeArtifact =
    state.selectedMode === "local_rerun" && state.latestLocalArtifact ? state.latestLocalArtifact : frozenArtifact;
  state.selectedPresetId = state.config.default_preset_id;
  state.selectedBudgetBytes = presetById(state.activeArtifact, state.selectedPresetId).budget_bytes;
  state.lastRunMessage =
    state.selectedMode === "local_rerun" && !state.latestLocalArtifact
      ? "No local rerun saved for this workload yet."
      : "Replay ready.";
  showFinalOutcome();
}

async function switchMode(mode) {
  state.selectedMode = mode;
  if (mode === "local_rerun") {
    state.latestLocalArtifact = await loadLatestLocalArtifact(state.selectedWorkloadId);
    state.activeArtifact = state.latestLocalArtifact || (await loadFrozenArtifact(state.selectedWorkloadId));
    state.lastRunMessage = state.latestLocalArtifact
      ? "Showing the latest local rerun. Click rerun to rebuild it on this machine."
      : "No local rerun saved yet. Click rerun to build one on this machine.";
  } else {
    state.activeArtifact = await loadFrozenArtifact(state.selectedWorkloadId);
    state.lastRunMessage = "Showing the accepted frozen replay artifact.";
  }
  const matchingPreset = presetById(state.activeArtifact, state.selectedPresetId);
  state.selectedBudgetBytes = matchingPreset ? matchingPreset.budget_bytes : state.activeArtifact.budget_slider.default_bytes;
  showFinalOutcome();
}

async function runReplay() {
  if (state.selectedMode === "frozen") {
    state.activeArtifact = await loadFrozenArtifact(state.selectedWorkloadId);
    state.lastRunMessage = "Replaying the accepted frozen artifact.";
    state.currentStep = 0;
    state.replayTargetStep = replayLimitForBudget(state.activeArtifact, currentBudgetBytes());
    renderAll();
    startPlayback();
    return;
  }

  state.isRunningLocalReplay = true;
  state.lastRunMessage = "Building a fresh local replay on this machine...";
  renderControls();

  const response = await getJson(`/api/rerun?workload_id=${encodeURIComponent(state.selectedWorkloadId)}`, {
    method: "POST",
  });
  if (!response.accepted) {
    throw new Error(response.error || "Could not start the local rerun.");
  }
  await pollRunStatus(state.selectedWorkloadId);
}

async function pollRunStatus(workloadId) {
  const poll = async () => {
    const status = await getJson(`/api/run-status?workload_id=${encodeURIComponent(workloadId)}`);
    if (status.state === "running") {
      state.lastRunMessage = `Local rerun in progress for ${workloadId}...`;
      renderControls();
      return new Promise((resolve) => setTimeout(() => resolve(poll()), 300));
    }
    state.isRunningLocalReplay = false;
    if (status.state === "failed") {
      state.lastRunMessage = status.error || "Local rerun failed.";
      renderControls();
      throw new Error(status.error || "Local rerun failed.");
    }
    state.latestLocalArtifact = status.artifact;
    state.activeArtifact = status.artifact;
    state.lastRunMessage = "Fresh local replay finished. You are now looking at this machine's artifact.";
    const matchingPreset = presetById(state.activeArtifact, state.selectedPresetId);
    state.selectedBudgetBytes = matchingPreset ? matchingPreset.budget_bytes : state.activeArtifact.budget_slider.default_bytes;
    state.currentStep = 0;
    state.replayTargetStep = replayLimitForBudget(state.activeArtifact, currentBudgetBytes());
    renderAll();
    startPlayback();
    state.isRunningLocalReplay = false;
    return status;
  };
  return poll();
}

function bindEvents() {
  document.getElementById("run-button").addEventListener("click", async () => {
    try {
      await runReplay();
    } catch (error) {
      state.isRunningLocalReplay = false;
      state.lastRunMessage = error.message;
      renderControls();
      alert(error.message);
    }
  });
  document.getElementById("play-toggle").addEventListener("click", () => {
    if (!currentArtifact()) return;
    if (state.playTimer) {
      stopPlayback();
      renderAll();
      return;
    }
    if (state.currentStep >= replayLimitForBudget(currentArtifact(), currentBudgetBytes())) {
      state.currentStep = 0;
    }
    startPlayback();
  });
  document.getElementById("timeline-play").addEventListener("click", () => {
    if (!currentArtifact()) return;
    if (state.playTimer) {
      stopPlayback();
      renderAll();
      return;
    }
    if (state.currentStep >= replayLimitForBudget(currentArtifact(), currentBudgetBytes())) {
      state.currentStep = 0;
    }
    startPlayback();
  });
  document.getElementById("timeline-reset").addEventListener("click", () => {
    resetPlayback();
  });
  document.querySelectorAll("[data-screen]").forEach((button) => {
    button.addEventListener("click", () => {
      setActiveScreen(button.dataset.screen);
    });
  });
}

async function initialize() {
  state.config = await getJson("/api/config");
  state.selectedWorkloadId = state.config.default_workload_id;
  state.selectedMode = "frozen";
  await switchWorkload(state.selectedWorkloadId);
  bindEvents();
  renderAll();
}

initialize().catch((error) => {
  const shell = document.querySelector(".page-shell");
  shell.innerHTML = `<div class="panel"><h1>Demo failed to load</h1><p>${error.message}</p></div>`;
});
