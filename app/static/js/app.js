"use strict";

// Upload form elements
const uploadForm = document.querySelector("#upload-form");
const fileInput = document.querySelector("#dataset-file");
const uploadButton = document.querySelector("#upload-button");
const uploadStatus = document.querySelector("#upload-status");

// Dataset preview elements
const resultsSection = document.querySelector("#dataset-results");
const datasetSummary = document.querySelector("#dataset-summary");
const previewHead = document.querySelector("#preview-head");
const previewBody = document.querySelector("#preview-body");

// Profile elements
const profileSection = document.querySelector("#profile-results");
const profileRows = document.querySelector("#profile-rows");
const profileColumns = document.querySelector("#profile-columns");
const profileDuplicates = document.querySelector("#profile-duplicates");
const profileBody = document.querySelector("#profile-body");

// Insights elements
const insightsSection = document.querySelector("#insights-section");
const insightsNumericCount = document.querySelector("#insights-numeric-count");
const insightsDuplicateCount = document.querySelector("#insights-duplicate-count");
const insightsMissingCount = document.querySelector("#insights-missing-count");
const insightsStatus = document.querySelector("#insights-status");
const insightsList = document.querySelector("#insights-list");
const aiInterpretation = document.querySelector("#ai-interpretation");

// Chart elements
const chartTypeSelect = document.querySelector("#chart-type");
const xColumnSelect = document.querySelector("#chart-x-column");
const yColumnSelect = document.querySelector("#chart-y-column");
const xColumnWrapper = document.querySelector("#x-column-wrapper");
const generateChartButton = document.querySelector("#generate-chart-button");
const chartStatus = document.querySelector("#chart-status");
const chartContainer = document.querySelector("#chart-container");

const MAX_FILE_SIZE = 10 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".csv", ".xlsx"];

let selectedDatasetFile = null;
let currentDatasetId = null;
let currentColumns = [];
let currentProfile = null;
let chartRequestNumber = 0;

// Upload and analyze a dataset.
uploadForm?.addEventListener("submit", async (event) => {
  event.preventDefault();

  const file = fileInput.files?.[0];

  if (!file) {
    showUploadStatus("Choose a CSV or XLSX file first.", true);
    return;
  }

  const validExtension = ALLOWED_EXTENSIONS.some((extension) =>
    file.name.toLowerCase().endsWith(extension)
  );

  if (!validExtension) {
    showUploadStatus("Choose a CSV or XLSX file.", true);
    return;
  }

  if (file.size === 0) {
    showUploadStatus("The selected file is empty.", true);
    return;
  }

  if (file.size > MAX_FILE_SIZE) {
    showUploadStatus("The file exceeds the 10 MB limit.", true);
    return;
  }

  selectedDatasetFile = null;
  currentDatasetId = null;
  currentColumns = [];
  currentProfile = null;
  generateChartButton.disabled = true;

  resultsSection.classList.add("hidden");
  profileSection.classList.add("hidden");

  clearChart("Upload a dataset to create a chart.");
  clearInsights("Upload a dataset to calculate insights.");

  uploadButton.disabled = true;
  uploadButton.textContent = "Analyzing...";

  try {
    showUploadStatus("Uploading and validating your dataset...", false);

    // Step 1: Upload the file and save its metadata in MySQL.
    const uploadData = new FormData();
    uploadData.append("file", file);

    const uploadResponse = await fetch("/api/upload", {
      method: "POST",
      body: uploadData,
    });

    const uploadResult = await readResponse(uploadResponse);

    if (
      !Number.isSafeInteger(uploadResult.dataset_id) ||
      uploadResult.dataset_id <= 0
    ) {
      throw new Error("The server did not return a valid dataset ID.");
    }

    currentDatasetId = uploadResult.dataset_id;
    const picker = document.querySelector("#saved-dataset");
    picker.add(new Option(uploadResult.filename, String(currentDatasetId)), 1);
    picker.value = String(currentDatasetId);
    document.querySelector("#delete-saved-dataset").classList.remove("hidden");

    renderDataset(uploadResult);

    showUploadStatus("Calculating data quality statistics...", false);

    // Step 2: Profile the dataset and associate the result with its ID.
    const profileData = new FormData();
    profileData.append("file", file);
    profileData.append("dataset_id", String(currentDatasetId));

    const profileResponse = await fetch("/api/profile", {
      method: "POST",
      body: profileData,
    });

    const profileResult = await readResponse(profileResponse);
    renderProfile(profileResult.profile);

    selectedDatasetFile = file;
    currentColumns = uploadResult.column_names;
    currentProfile = profileResult.profile;

    populateChartSelectors(currentColumns, currentProfile);
    generateChartButton.disabled = !currentColumns.length;

    // Step 3: Generate and save deterministic insights.
    showUploadStatus(
      "Dataset uploaded. Generating evidence-based insights...",
      false
    );

    try {
      await loadInsights(file, currentDatasetId);
    } catch (error) {
      showInsightsStatus(
        error instanceof Error
          ? `Insights could not be generated: ${error.message}`
          : "Insights could not be generated. Please try again.",
        true
      );
    }

    // Refresh history only after profile and insights processing finishes.
    // This helps the history display reflect the latest saved status.
    if (currentDatasetId) {
      await loadAnalysisHistory(currentDatasetId);
    }

    showUploadStatus(
      "Dataset preview and profile generated successfully.",
      false
    );

    showChartStatus(
      "Choose a chart type and columns, then select Generate chart.",
      false
    );
  } catch (error) {
    selectedDatasetFile = null;
    currentDatasetId = null;
    currentColumns = [];
    currentProfile = null;
    generateChartButton.disabled = true;

    showUploadStatus(
      error instanceof Error
        ? error.message
        : "An unexpected error occurred during upload.",
      true
    );
  } finally {
    uploadButton.disabled = false;
    uploadButton.textContent = "Analyze dataset";
  }
});

async function readResponse(response) {
  const result = await response.json().catch(() => ({}));

  if (!response.ok) {
    const detail = result.detail;

    throw new Error(
      typeof detail === "string"
        ? detail
        : `Request failed with status ${response.status}.`
    );
  }

  return result;
}

function showUploadStatus(message, isError) {
  uploadStatus.textContent = isError ? "Action needed: " + message : message;
  uploadStatus.classList.toggle("text-red-700", isError);
  uploadStatus.classList.toggle("text-slate-600", !isError);
}

function showChartStatus(message, isError) {
  chartStatus.textContent = isError ? "Action needed: " + message : message;
  chartStatus.classList.toggle("text-red-700", isError);
  chartStatus.classList.toggle("text-slate-600", !isError);
}

function showInsightsStatus(message, isError) {
  if (!insightsStatus) return;

  insightsStatus.textContent = isError ? "Action needed: " + message : message;
  insightsStatus.classList.toggle("text-red-700", isError);
  insightsStatus.classList.toggle("text-slate-600", !isError);
}

// Render the uploaded dataset preview.
function renderDataset(dataset) {
  previewHead.replaceChildren();
  previewBody.replaceChildren();

  datasetSummary.textContent =
    `${dataset.filename}: ${dataset.rows.toLocaleString()} rows, ` +
    `${dataset.columns.toLocaleString()} columns.`;

  previewBody.closest("table").classList.toggle("wide-preview", dataset.column_names.length > 7);
  const headerRow = document.createElement("tr");

  for (const column of dataset.column_names) {
    const header = document.createElement("th");

    header.scope = "col";
    header.className =
      "whitespace-nowrap px-4 py-3 font-semibold text-slate-700";
    header.textContent = String(column);

    headerRow.appendChild(header);
  }

  previewHead.appendChild(headerRow);

  for (const record of dataset.preview) {
    const row = document.createElement("tr");

    for (const column of dataset.column_names) {
      const cell = document.createElement("td");

      cell.className = "whitespace-nowrap px-4 py-3 text-slate-600";
      cell.dataset.label = column;
      cell.textContent = String(record[column] ?? "");

      row.appendChild(cell);
    }

    previewBody.appendChild(row);
  }

  resultsSection.classList.remove("hidden");
}

// Render the data-quality profile.
function renderProfile(profile) {
  profileRows.textContent = Number(profile.row_count).toLocaleString();
  profileColumns.textContent = Number(profile.column_count).toLocaleString();
  profileDuplicates.textContent =
    Number(profile.duplicate_rows).toLocaleString();

  profileBody.replaceChildren();
  const labels = Array.from(profileBody.closest("table").querySelectorAll("thead th"), th => th.textContent.trim());

  for (const column of profile.columns) {
    const row = document.createElement("tr");

    appendCell(row, column.name);
    appendCell(row, column.data_type);

    appendCell(
      row,
      `${column.missing_count.toLocaleString()} ` +
        `(${column.missing_percentage}%)`
    );

    appendCell(row, column.unique_count.toLocaleString());
    appendCell(row, column.constant ? "Yes" : "No");

    const summary = column.numeric_summary;

    const summaryText = summary
      ? `Min: ${formatNumber(summary.minimum)} · ` +
        `Max: ${formatNumber(summary.maximum)} · ` +
        `Mean: ${formatNumber(summary.mean)} · ` +
        `Median: ${formatNumber(summary.median)}`
      : "Not applicable";

    appendCell(row, summaryText);

    const outlierText = summary
      ? `${Number(summary.outlier_count).toLocaleString()} detected`
      : "Not applicable";

    appendCell(row, outlierText);
    Array.from(row.cells).forEach((cell, index) => { cell.dataset.label = labels[index]; });
    profileBody.appendChild(row);
  }

  profileSection.classList.remove("hidden");
}

function appendCell(row, value) {
  const cell = document.createElement("td");

  cell.className = "px-4 py-3 align-top text-slate-600";
  cell.textContent = String(value ?? "");

  row.appendChild(cell);
}

function formatNumber(value) {
  if (value === null || value === undefined) {
    return "N/A";
  }

  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "N/A";
  }

  return value.toLocaleString(undefined, {
    maximumFractionDigits: 2,
  });
}

// Request deterministic insights and associate them with the saved dataset.
async function loadInsights(file, datasetId) {
  if (
    !insightsSection ||
    !insightsNumericCount ||
    !insightsDuplicateCount ||
    !insightsMissingCount ||
    !insightsList
  ) {
    throw new Error(
      "The insights section is missing from dashboard.html."
    );
  }

  if (!Number.isSafeInteger(datasetId) || datasetId <= 0) {
    throw new Error("A valid dataset ID is required to save insights.");
  }

  insightsSection.classList.remove("hidden");
  showInsightsStatus("Calculating findings from your dataset...", false);
  insightsList.replaceChildren();

  const formData = new FormData();
  formData.append("file", file);
  formData.append("dataset_id", String(datasetId));

  formData.set("include_ai", String(document.querySelector("#include-ai").checked));
  const response = await fetch("/api/insights", {
    method: "POST",
    body: formData,
  });

  const result = await readResponse(response);

  renderInsights(result.analysis);
  const messages = {
    rejected: "The AI response failed evidence validation. Calculated findings are shown above.",
    quota_reached: "Daily AI request limit reached. Calculated findings are shown above.",
    disabled: "AI interpretation was turned off for this upload.",
  };
  aiInterpretation.textContent = result.ai_interpretation || messages[result.validation_status] || "AI interpretation is unavailable for this analysis.";
}

function renderInsights(analysis) {
  insightsNumericCount.textContent =
    Number(analysis.numeric_column_count).toLocaleString();

  insightsDuplicateCount.textContent =
    Number(analysis.duplicate_row_count).toLocaleString();

  insightsMissingCount.textContent =
    Number(analysis.missing_columns_count).toLocaleString();

  insightsList.replaceChildren();

  const findings = Array.isArray(analysis.insights)
    ? analysis.insights
    : [];

  if (findings.length === 0) {
    const emptyState = document.createElement("div");
    emptyState.className = "border border-slate-200 bg-white p-5";

    const heading = document.createElement("h3");
    heading.className = "font-semibold text-slate-900";
    heading.textContent = "No findings detected";

    const description = document.createElement("p");
    description.className = "mt-2 text-sm text-slate-600";
    description.textContent =
      "The current checks did not identify any findings to report. " +
      "This does not guarantee that the dataset has no issues or patterns.";

    emptyState.append(heading, description);
    insightsList.appendChild(emptyState);
  } else {
    for (const finding of findings) {
      insightsList.appendChild(createInsightCard(finding));
    }
  }

  if (analysis.insights_truncated) {
    const notice = document.createElement("p");
    notice.className = "text-sm text-slate-600";
    notice.textContent =
      "Only the first set of findings is displayed. " +
      "Additional findings were omitted by the analysis limit.";

    insightsList.appendChild(notice);
  }

  showInsightsStatus(
    `Analysis complete for ${Number(analysis.row_count).toLocaleString()} rows and ${Number(analysis.column_count).toLocaleString()} columns.`,
    false
  );
}

function createInsightCard(finding) {
  const card = document.createElement("article");
  card.className = "border border-slate-200 bg-white p-5";

  const category = document.createElement("p");
  category.className =
    "text-xs font-semibold uppercase tracking-wide text-blue-700";
  category.textContent = formatCategory(finding.category);

  const title = document.createElement("h3");
  title.className = "mt-2 font-semibold text-slate-900";
  title.textContent = String(finding.title ?? "Finding");

  const description = document.createElement("p");
  description.className = "mt-2 text-sm leading-6 text-slate-600";
  description.textContent = String(
    finding.description ?? "No description was provided."
  );

  card.append(category, title, description);
  if (finding.recommendation) {
    const action = document.createElement("p");
    action.className = "mt-2 text-sm text-slate-700";
    action.textContent = "Suggested action: " + finding.recommendation;
    card.appendChild(action);
  }

  return card;
}

function formatCategory(category) {
  const labels = {
    business: "Business performance",
    data_quality: "Data quality",
    relationship: "Relationship",
  };

  return labels[category] ?? "Finding";
}

function clearInsights(message) {
  if (insightsSection) {
    aiInterpretation.textContent = "";
    insightsSection.classList.add("hidden");
  }

  if (insightsList) {
    insightsList.replaceChildren();
  }

  if (insightsNumericCount) insightsNumericCount.textContent = "0";
  if (insightsDuplicateCount) insightsDuplicateCount.textContent = "0";
  if (insightsMissingCount) insightsMissingCount.textContent = "0";

  showInsightsStatus(message, false);
}
// Populate chart selectors using the uploaded dataset's profile.
function populateChartSelectors(columnNames, profile) {
  const numericColumns = profile.columns
    .filter((column) => column.numeric_summary !== undefined)
    .map((column) => column.name);

  const numericNames = new Set(numericColumns);

  const categoryColumns = columnNames.filter(
    (column) => !numericNames.has(column)
  );

  fillSelect(
    yColumnSelect,
    numericColumns,
    "No numeric columns available"
  );

  fillSelect(
    xColumnSelect,
    categoryColumns,
    "No category columns available"
  );

  updateChartControls();

  const hasNumericColumn = numericColumns.length > 0;
  const hasCategoryColumn = categoryColumns.length > 0;

  generateChartButton.disabled = !hasNumericColumn;

  if (!hasNumericColumn) {
    showChartStatus(
      "This dataset has no numeric columns suitable for these charts.",
      true
    );
  } else if (
    chartTypeSelect.value === "comparison" &&
    !hasCategoryColumn
  ) {
    showChartStatus(
      "No category columns were detected. Choose Numeric distribution instead.",
      false
    );
  }
}

function fillSelect(selectElement, values, emptyMessage) {
  selectElement.replaceChildren();

  if (values.length === 0) {
    const option = document.createElement("option");

    option.value = "";
    option.textContent = emptyMessage;

    selectElement.appendChild(option);
    return;
  }

  for (const value of values) {
    const option = document.createElement("option");

    option.value = value;
    option.textContent = value;

    selectElement.appendChild(option);
  }
}

function updateChartControls() {
  const isComparison = chartTypeSelect.value !== "distribution";

  xColumnWrapper.classList.toggle("hidden", !isComparison);

  if (isComparison && xColumnSelect.options.length > 0) {
    const selectedX = xColumnSelect.value;

    if (selectedX === yColumnSelect.value) {
      const alternative = Array.from(xColumnSelect.options).find(
        (option) => option.value !== yColumnSelect.value
      );

      if (alternative) {
        xColumnSelect.value = alternative.value;
      }
    }
  }
}

chartTypeSelect?.addEventListener("change", () => {
  updateChartControls();
  updateChartHelpText(chartTypeSelect.value);

  if (selectedDatasetFile) {
    showChartStatus(
      "Chart settings changed. Select Generate chart to update the visualization.",
      false
    );
  }
});

yColumnSelect?.addEventListener("change", updateChartControls);

xColumnSelect?.addEventListener("change", () => {
  showChartStatus(
    "Category changed. Select Generate chart to update the visualization.",
    false
  );
});

// Request chart data from FastAPI and render it with Plotly.
generateChartButton?.addEventListener("click", async () => {
  if (!selectedDatasetFile) {
    showChartStatus("Upload a dataset first.", true);
    return;
  }

  if (typeof window.Plotly === "undefined") {
    showChartStatus(
      "The chart library could not load. Refresh the page and try again.",
      true
    );
    return;
  }

  const chartType = chartTypeSelect.value;
  const xColumn = xColumnSelect.value;
  const yColumn = yColumnSelect.value;

  if (!yColumn) {
    showChartStatus("Choose a numeric column.", true);
    return;
  }

  if (chartType === "comparison" && !xColumn) {
    showChartStatus(
      "This dataset has no category column for comparison.",
      true
    );
    return;
  }

  if (chartType === "comparison" && xColumn === yColumn) {
    showChartStatus(
      "Choose different category and numeric columns.",
      true
    );
    return;
  }

  const requestId = ++chartRequestNumber;

  generateChartButton.disabled = true;
  generateChartButton.textContent = "Generating...";
  showChartStatus("Preparing chart data...", false);

  try {
    const formData = new FormData();

    formData.append("file", selectedDatasetFile);
    formData.append("chart_type", chartType);
    formData.append("y_column", yColumn);

    if (chartType !== "distribution") {
      formData.append("x_column", xColumn);
    }

    const response = await fetch("/api/charts", {
      method: "POST",
      body: formData,
    });

    const result = await readResponse(response);

    if (requestId !== chartRequestNumber) return;

    renderChart(result.chart);

    showChartStatus("Chart generated from your uploaded dataset.", false);
  } catch (error) {
    if (requestId === chartRequestNumber) {
      showChartStatus(
        error instanceof Error
          ? error.message
          : "Unable to generate the chart.",
        true
      );
    }
  } finally {
    if (requestId === chartRequestNumber) {
      generateChartButton.disabled = false;
      generateChartButton.textContent = "Generate chart";
    }
  }
});

// Update the chart explanation to match the selected chart type.
function updateChartHelpText(chartType) {
  const helpText = document.querySelector("#chart-help-text");

  if (!helpText) return;

  const commonText =
    "Charts are based on the uploaded data and may exclude invalid or missing values.";

  const isComparison = chartType === "comparison";
  if (chartType === "totals" || chartType === "trend") {
    helpText.textContent = chartType === "trend"
      ? "Choose a date column. The line shows recorded totals by month. Missing months have unknown totals."
      : "Bars show the 20 largest named category totals.";
    return;
  }

  helpText.textContent = isComparison
    ? "Category comparisons display averages, not totals. " + commonText
    : "Numeric distributions show the number of records within value ranges. " +
        commonText;
}

function renderChart(chart) {
  const isComparison = chart.chart_type !== "distribution";

  updateChartHelpText(chart.chart_type);

  let trace;
  let layout;

  if (isComparison) {
    trace = {
      type: chart.chart_type === "trend" ? "scatter" : "bar",
      x: chart.categories,
      y: chart.values,
      customdata: chart.counts,
      hovertemplate:
        "%{x}<br>" + (chart.chart_type === "comparison" ? "Average" : "Total") + ": %{y:,.2f}" +
        "<br>Records: %{customdata}<extra></extra>",
    };

    layout = {
      title: { text: chart.title, x: 0, xanchor: "left" },
      xaxis: {
        title: { text: chart.x_label },
        automargin: true,
      },
      yaxis: {
        title: { text: chart.y_label },
        rangemode: "tozero",
        automargin: true,
      },
      margin: { t: 65, r: 25, b: 80, l: 70 },
      showlegend: false,
      paper_bgcolor: "#ffffff",
      plot_bgcolor: "#ffffff",
      font: { family: "Arial, sans-serif", color: "#304a43" },
    };
  } else {
    trace = {
      type: "histogram",
      x: chart.values,
      nbinsx: Math.min(
        30,
        Math.max(5, Math.ceil(Math.sqrt(chart.values.length)))
      ),
      hovertemplate:
        "Value range: %{x}<br>Records: %{y}<extra></extra>",
    };

    layout = {
      title: { text: chart.title, x: 0, xanchor: "left" },
      xaxis: {
        title: { text: chart.x_label },
        automargin: true,
      },
      yaxis: {
        title: { text: chart.y_label },
        rangemode: "tozero",
        automargin: true,
      },
      margin: { t: 65, r: 25, b: 70, l: 70 },
      showlegend: false,
      paper_bgcolor: "#ffffff",
      plot_bgcolor: "#ffffff",
      font: { family: "Arial, sans-serif", color: "#304a43" },
    };
  }

  layout.colorway = ["#236b58"];
  layout.transition = { duration: 0 };
  window.Plotly.react(
    chartContainer,
    [trace],
    layout,
    {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["lasso2d", "select2d"],
    }
  );
}

function clearChart(message) {
  chartRequestNumber += 1;

  if (typeof window.Plotly !== "undefined" && chartContainer) {
    window.Plotly.purge(chartContainer);
  }

  if (chartContainer) {
    chartContainer.replaceChildren();
  }

  if (chartStatus) {
    showChartStatus(message, false);
  }
}

/* Saved analysis history */

const historyStatus = document.querySelector("#history-status");
const historyList = document.querySelector("#history-list");
const refreshHistoryButton = document.querySelector(
  "#refresh-history-button"
);

async function loadAnalysisHistory(datasetId) {
  if (!historyStatus || !historyList) return;

  historyStatus.textContent = "Loading saved analysis...";
  historyList.replaceChildren();

  try {
    const response = await fetch(
      `/api/datasets/${encodeURIComponent(datasetId)}/history`
    );

    const result = await readResponse(response);

    renderAnalysisHistory(result);
  } catch (error) {
    historyStatus.textContent =
      error instanceof Error
        ? `Could not load analysis history: ${error.message}`
        : "Could not load analysis history.";
  }
}

function renderAnalysisHistory(result) {
  historyList.replaceChildren();

  const runs = Array.isArray(result.analysis_runs)
    ? result.analysis_runs
    : [];

  if (runs.length === 0) {
    historyStatus.textContent = "No saved analysis runs were found.";
    return;
  }

  historyStatus.textContent =
    `${runs.length} saved analysis run${runs.length === 1 ? "" : "s"} ` +
    `for ${result.filename}.`;

  for (const run of runs) {
    const card = document.createElement("article");
    card.className = "border border-slate-200 bg-white p-5";

    const heading = document.createElement("div");
    heading.className =
      "flex flex-wrap items-start justify-between gap-3";

    const details = document.createElement("div");

    const title = document.createElement("h4");
    title.className = "font-semibold text-slate-900";
    title.textContent = result.filename;

    const metadata = document.createElement("p");
    metadata.className = "mt-1 text-sm text-slate-600";
    metadata.textContent =
      `Dataset #${result.dataset_id} · Run #${run.id}`;

    const date = document.createElement("p");
    date.className = "mt-1 text-xs text-slate-500";
    date.textContent = run.created_at
      ? `Created: ${formatHistoryDate(run.created_at)}`
      : "Creation date unavailable";

    details.append(title, metadata, date);

    const status = document.createElement("span");
    status.className =
      "inline-flex border border-slate-200 px-2 py-1 text-xs font-medium text-slate-700";

    const normalizedStatus = String(run.status ?? "unknown").toLowerCase();

    const statusLabels = {
      completed: "Completed",
      pending: "Pending",
      running: "Running",
      failed: "Failed",
    };

    status.textContent = statusLabels[normalizedStatus] ?? "Unknown";

    heading.append(details, status);

    const summary = document.createElement("p");
    summary.className = "mt-3 text-sm text-slate-600";

    const profile = run.profile;

    if (profile) {
      summary.textContent =
        `${Number(profile.row_count ?? 0).toLocaleString()} rows · ` +
        `${Number(profile.column_count ?? 0).toLocaleString()} columns`;
    } else {
      summary.textContent = "Profile results are not available.";
    }

    const viewButton = document.createElement("button");
    viewButton.type = "button";
    viewButton.className =
      "mt-4 rounded-md border border-slate-300 bg-white px-4 py-2 " +
      "text-sm font-medium text-slate-700 hover:bg-slate-50 " +
      "focus:outline-none focus:ring-2 focus:ring-blue-600";
    viewButton.textContent = "View saved results";

    viewButton.addEventListener("click", () => {
      showSavedAnalysis(run);
    });

    card.append(heading, summary, viewButton);
    if (run.insights) {
      const report = document.createElement("a");
      report.href = `/api/datasets/${result.dataset_id}/runs/${run.id}/report.pdf`;
      report.className = viewButton.className;
      report.textContent = "Download PDF report";
      card.appendChild(report);
    }
    historyList.appendChild(card);
  }
}

function formatHistoryDate(value) {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Unknown date";
  }

  return date.toLocaleString();
}

function showSavedAnalysis(run) {
  const resultSection = document.querySelector("#saved-analysis-results");

  if (!resultSection) return;

  const title = document.querySelector("#saved-analysis-title");
  const content = document.querySelector("#saved-analysis-content");

  if (!title || !content) return;

  title.textContent = `Saved analysis run #${run.id}`;
  content.replaceChildren();

  const profile = run.profile;
  const insights = run.insights;
  if (!profile && !insights) {
    content.textContent = "This run has no saved profile or insights.";
  }

  if (profile) {
    const profileHeading = document.createElement("h5");
    profileHeading.className = "font-semibold text-slate-900";
    profileHeading.textContent = "Data profile";

    const profileSummary = document.createElement("p");
    profileSummary.className = "mt-2 text-sm text-slate-600";
    profileSummary.textContent =
      `${profile.row_count} rows, ${profile.column_count} columns, ` +
      `${profile.duplicate_rows ?? 0} duplicate rows.`;

    content.append(profileHeading, profileSummary);
  }

  if (insights) {
    const insightsHeading = document.createElement("h5");
    insightsHeading.className = "mt-4 font-semibold text-slate-900";
    insightsHeading.textContent = "Insights summary";

    const insightsSummary = document.createElement("p");
    insightsSummary.className = "mt-2 text-sm text-slate-600";
    insightsSummary.textContent =
      `${insights.numeric_column_count ?? 0} numeric columns, ` +
      `${insights.duplicate_row_count ?? 0} duplicate rows, ` +
      `${insights.missing_columns_count ?? 0} columns with missing data.`;

    content.append(insightsHeading, insightsSummary);
    if (insights.ai_interpretation) {
      const heading = document.createElement("h5");
      heading.className = insightsHeading.className;
      heading.textContent = insights.validation_status === "verified"
        ? "Verified AI-selected findings" : "AI interpretation (historical, unverified)";
      const explanation = document.createElement("p");
      explanation.className = "mt-2 whitespace-pre-line text-sm text-slate-600";
      explanation.textContent = insights.ai_interpretation;
      content.append(heading, explanation);
    }

    const findings = Array.isArray(insights.insights)
      ? insights.insights
      : [];

    for (const finding of findings) {
      const item = document.createElement("article");
      item.className = "mt-3 border border-slate-200 p-4";

      const findingTitle = document.createElement("h6");
      findingTitle.className = "font-medium text-slate-900";
      findingTitle.textContent = String(finding.title ?? "Finding");

      const description = document.createElement("p");
      description.className = "mt-1 text-sm text-slate-600";
      description.textContent = String(finding.description ?? "");

      item.append(findingTitle, description);
      content.appendChild(item);
    }

    if (findings.length === 0) {
      const empty = document.createElement("p");
      empty.className = "mt-2 text-sm text-slate-600";
      empty.textContent =
        "No findings were recorded for this analysis.";
      content.appendChild(empty);
    }
  }

  resultSection.classList.remove("hidden");
  resultSection.scrollIntoView({ behavior: "auto", block: "start" });
}

refreshHistoryButton?.addEventListener("click", () => {
  const selected = document.querySelector("#saved-dataset").value;
  if (selected) {
    loadAnalysisHistory(selected);
  } else if (historyStatus) {
    historyStatus.textContent =
      "Upload a dataset first to load its saved analysis history.";
  }
});

document.querySelector("#saved-dataset")?.addEventListener("change", (event) => {
  document.querySelector("#delete-saved-dataset").classList.toggle("hidden", !event.target.value);
  historyList.replaceChildren();
  if (event.target.value) loadAnalysisHistory(event.target.value);
  else historyStatus.textContent = "Select a saved dataset to view its history.";
});

document.querySelector("#delete-saved-dataset")?.addEventListener("submit", (event) => {
  const picker = document.querySelector("#saved-dataset");
  if (!picker.value || !window.confirm(`Permanently delete ${picker.selectedOptions[0].text} and its reports?`)) {
    event.preventDefault();
    return;
  }
  event.currentTarget.action = `/datasets/${encodeURIComponent(picker.value)}/delete`;
});

const fileDrop = document.querySelector("#file-drop");
fileDrop.addEventListener("dragover", (event) => {
  event.preventDefault();
  fileDrop.classList.add("is-over");
});
fileDrop.addEventListener("dragleave", () => fileDrop.classList.remove("is-over"));
fileDrop.addEventListener("drop", (event) => {
  event.preventDefault();
  fileDrop.classList.remove("is-over");
  const files = event.dataTransfer.files;
  if (files.length !== 1) {
    showUploadStatus("Choose one spreadsheet at a time.", true);
    return;
  }
  const input = document.querySelector("#dataset-file");
  input.files = files;
  input.dispatchEvent(new Event("change", { bubbles: true }));
  showUploadStatus("File selected. Choose Analyze dataset to continue.", false);
});
