const upload = document.querySelector("#upload-form");
const fileInput = document.querySelector("#cv");
const profile = document.querySelector("#profile");
const drop = document.querySelector(".drop");
const result = document.querySelector("#result");
const search = document.querySelector("#skill-search");
const chips = [...document.querySelectorAll(".chip")];
const uploadStatus = document.querySelector("#upload-status");
const predictionStatus = document.querySelector("#prediction-status");
let selectedFile;

function status(element, message, error = false) {
  element.textContent = message;
  element.classList.toggle("error", error);
}

function updateSkills() {
  const query = search.value.trim().toLowerCase();
  let count = 0;
  for (const chip of chips) {
    const input = chip.querySelector("input");
    chip.hidden = !input.checked && !input.value.toLowerCase().includes(query);
    count += Number(input.checked);
  }
  document.querySelector("#skill-count").textContent = `${count} kỹ năng đã chọn`;
}

function choose(file) {
  selectedFile = file;
  document.querySelector("#filename").textContent = file ? file.name : "PDF, DOCX hoặc TXT · Tối đa 5 MB";
  status(uploadStatus, "");
}

async function post(url, options) {
  const response = await fetch(url, {method: "POST", ...options});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Không xử lý được yêu cầu. Vui lòng thử lại.");
  return data;
}

fileInput.addEventListener("change", () => choose(fileInput.files[0]));
drop.addEventListener("dragover", event => {
  event.preventDefault();
  drop.classList.add("active");
});
drop.addEventListener("dragleave", () => drop.classList.remove("active"));
drop.addEventListener("drop", event => {
  event.preventDefault();
  drop.classList.remove("active");
  choose(event.dataTransfer.files[0]);
});
search.addEventListener("input", updateSkills);
profile.addEventListener("input", () => { result.hidden = true; });
profile.addEventListener("change", updateSkills);

upload.addEventListener("submit", async event => {
  event.preventDefault();
  if (!selectedFile || selectedFile.size > 5 * 1024 * 1024) {
    status(uploadStatus, selectedFile ? "CV vượt quá 5 MB." : "Hãy chọn một tệp CV.", true);
    return;
  }
  const button = document.querySelector("#read");
  const body = new FormData();
  body.append("cv", selectedFile);
  button.disabled = true;
  status(uploadStatus, "Đang đọc CV…");
  try {
    const data = await post("/api/cv", {body});
    for (const key of ["title", "role", "city", "level", "years"]) {
      profile.elements.namedItem(key).value = data[key] ?? "";
    }
    for (const chip of chips) {
      const input = chip.querySelector("input");
      input.checked = data.skills.includes(input.value);
    }
    search.value = "";
    updateSkills();
    result.hidden = true;
    const roles = data.roles.length ? ` Nhóm vị trí phù hợp: ${data.roles.join(", ")}.` : "";
    status(uploadStatus, `Đã đọc CV.${roles} Kiểm tra thông tin gợi ý và điền các mục còn thiếu.`);
    fileInput.value = "";
    selectedFile = undefined;
  } catch (error) {
    status(uploadStatus, error.message, true);
  } finally {
    button.disabled = false;
  }
});

profile.addEventListener("submit", async event => {
  event.preventDefault();
  const fields = new FormData(profile);
  const data = Object.fromEntries(fields);
  data.skills = fields.getAll("skills");
  const button = document.querySelector("#predict");
  button.disabled = true;
  result.hidden = true;
  status(predictionStatus, "Đang tính mức lương. Lần đầu có thể mất vài giây…");
  try {
    const prediction = await post("/api/luong", {
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(data)
    });
    const format = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 1});
    document.querySelector("#point").textContent = format.format(prediction.estimate);
    document.querySelector("#range").textContent = `${format.format(prediction.low)}–${format.format(prediction.high)}`;
    status(predictionStatus, "");
    result.hidden = false;
    result.focus();
  } catch (error) {
    status(predictionStatus, error.message, true);
  } finally {
    button.disabled = false;
  }
});
