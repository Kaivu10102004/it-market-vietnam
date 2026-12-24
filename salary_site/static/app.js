const upload = document.querySelector("#upload-form");
const fileInput = document.querySelector("#cv");
const profile = document.querySelector("#profile");
const drop = document.querySelector(".drop");
const result = document.querySelector("#ket-qua");
const search = document.querySelector("#skill-search");
const chips = [...document.querySelectorAll(".chip")];
const uploadStatus = document.querySelector("#upload-status");
const predictionStatus = document.querySelector("#prediction-status");
let selectedFile;
let cvFacts = null;   // thông tin mục CV, chỉ nằm trong bộ nhớ của trang
let baseline = null;  // lần phân tích dùng làm mốc so sánh
let latest = null;
let revision = 0;     // tăng khi hồ sơ đổi, để bỏ kết quả cũ về muộn
const format = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 1});
const PART_NAMES = {skills: "Kỹ năng", experience: "Kinh nghiệm", presentation: "Trình bày"};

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
function invalidate(event) {
  if (event.target === search) return;
  revision += 1;
  result.hidden = true;
}
profile.addEventListener("input", invalidate);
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
    cvFacts = data.cv;
    for (const key of ["title", "role", "city", "level", "years"]) {
      const field = profile.elements.namedItem(key);
      // Đang so điểm: giữ vị trí cũ, và giữ mục mà bản CV mới không đọc ra.
      if (baseline && (key === "role" || data[key] === "" || data[key] === null
          || (key === "level" && !data.title))) continue;
      field.value = data[key] ?? "";
    }
    for (const chip of chips) {
      const input = chip.querySelector("input");
      input.checked = data.all_skills.includes(input.value);
    }
    search.value = "";
    updateSkills();
    revision += 1;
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

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function fill(selector, nodes, empty) {
  document.querySelector(selector).replaceChildren(...(nodes.length ? nodes : [element("li", empty, "muted")]));
}

function partDetail(key, part) {
  if (!part) return "Tải CV để chấm phần này.";
  if (key === "presentation") return "Mục CV, liên hệ, link và số liệu thành tích.";
  if (!part.jobs) return "Không đủ tin để so sánh.";
  const sample = `${format.format(part.jobs)} tin${part.small_sample ? ", mẫu nhỏ" : ""}`;
  return key === "skills"
    ? `Đáp ứng ${Math.round(part.coverage * 100)}% yêu cầu ở nhóm tin khớp nhất (xét ${sample}).`
    : `Đủ số năm cho ${Math.round(part.share_met * 100)}% số tin (xét ${sample}).`;
}

function signed(value) {
  return `${value > 0 ? "+" : ""}${format.format(value)}`;
}

function renderScore(score) {
  const before = baseline.score;
  document.querySelector("#score-context").textContent = `So với tin tuyển dụng nhóm ${score.role}.`;
  document.querySelector("#total").textContent = score.total ?? "–";
  document.querySelector("#total-note").textContent =
    score.total === null ? "Chưa có điểm tổng vì bạn chưa tải CV." : "trên 100 điểm";
  document.querySelector("#compare").textContent = before === score || score.total === null ? ""
    : `Mốc so sánh ${before.total} điểm, hiện tại ${score.total} điểm (${signed(score.total - before.total)}).`;
  document.querySelector("#reset-baseline").hidden = before === score;

  const parts = Object.entries(PART_NAMES).map(([key, name]) => {
    const part = score.parts[key];
    const max = part ? part.max : 25;
    const box = element("div", undefined, "score-part");
    box.style.flexGrow = max;
    const meter = element("meter");
    meter.max = max;
    meter.value = part ? part.points : 0;
    meter.setAttribute("aria-label", name);
    let value = part ? `${name} ${format.format(part.points)}/${max}` : `${name} chưa chấm`;
    const old = before.parts[key];
    if (part && old && before !== score && part.points !== old.points) {
      value += ` (${signed(Math.round((part.points - old.points) * 10) / 10)})`;
    }
    box.append(element("strong", value), meter, element("span", partDetail(key, part), "muted"));
    return box;
  });
  document.querySelector("#score-parts").replaceChildren(...parts);
}

function learnRow(row) {
  const item = element("li");
  item.append(element("strong", row.skill),
    element("span", `${format.format(row.jobs)} tin yêu cầu. Điểm ${signed(row.gain)}, khớp thêm ${format.format(row.new_matches)} tin.`),
    element("span", row.idea, "muted"));
  const chip = chips.find(c => c.querySelector("input").value === row.skill);
  if (chip) {
    const button = element("button", "Tôi đã có kỹ năng này", "pill light");
    button.type = "button";
    button.addEventListener("click", () => {
      chip.querySelector("input").checked = true;
      updateSkills();
      revision += 1;
      profile.requestSubmit();
    });
    item.append(button);
  }
  return item;
}

function jobRow(job) {
  const item = element("li");
  const title = element("strong");
  if (/^https?:\/\//.test(job.url)) {
    const link = element("a", job.title);
    link.href = job.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    title.append(link);
  } else {
    title.textContent = job.title;
  }
  const years = job.required_years === null ? "không nêu số năm" : `từ ${format.format(job.required_years)} năm`;
  item.append(title,
    element("span", [job.company || "Không rõ công ty", job.city, years].filter(Boolean).join(", "), "muted"),
    element("span", `Khớp: ${job.matched.join(", ")}`),
    element("span", `Thiếu: ${job.missing.join(", ") || "không"}`));
  return item;
}

function render(data) {
  latest = data.score;
  // Đổi vị trí hoặc mới có CV thì điểm cũ không còn so được.
  if (!baseline || baseline.role !== latest.role || (baseline.score.total === null) !== (latest.total === null)) {
    baseline = {role: latest.role, score: latest};
  }
  renderScore(latest);
  document.querySelector("#salary-model").textContent = ({stack: "(Stacking)", vote: "(Voting)", rf: "(Random Forest)"})[data.salary_model];
  document.querySelector("#point").textContent = format.format(data.salary.estimate);
  document.querySelector("#range").textContent = `${format.format(data.salary.low)}–${format.format(data.salary.high)}`;
  const market = data.market.salary;
  document.querySelector("#market-salary").textContent = market
    ? `Tin nhóm này: một nửa có mức lương giữa trong khoảng ${format.format(market.p25)}–${format.format(market.p75)} triệu (${format.format(market.n)} tin có lương).`
    : "Nhóm này chưa có tin ghi lương.";
  fill("#fixes", (data.fixes ?? []).map(fix => {
    const item = element("li");
    item.append(element("span", fix.text),
      element("span", fix.gain ? `Điểm +${format.format(fix.gain)}` : "Không đổi điểm", "muted"));
    return item;
  }), data.fixes ? "Không thấy mục nào cần sửa ngay." : "Tải CV để nhận gợi ý sửa.");
  fill("#learn", data.learn.map(learnRow), "Không thấy kỹ năng phổ biến nào còn thiếu.");
  fill("#jobs", data.jobs.map(jobRow), "Chưa có tin khớp. Hãy đánh dấu thêm kỹ năng bạn đang có.");
}

profile.addEventListener("submit", async event => {
  event.preventDefault();
  const fields = new FormData(profile);
  const data = Object.fromEntries(fields);
  data.skills = fields.getAll("skills");
  data.cv = cvFacts;
  const button = document.querySelector("#predict");
  const sent = revision;
  button.disabled = true;
  result.hidden = true;
  status(predictionStatus, "Đang phân tích hồ sơ. Lần đầu có thể mất vài giây…");
  try {
    const analysis = await post("/api/phan-tich", {
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(data)
    });
    status(predictionStatus, "");
    if (sent !== revision) return;
    render(analysis);
    result.hidden = false;
    result.focus();
  } catch (error) {
    status(predictionStatus, error.message, true);
  } finally {
    button.disabled = false;
  }
});

document.querySelector("#new-cv").addEventListener("click", () => {
  document.querySelector("#uoc-luong").scrollIntoView();
  fileInput.click();
});
document.querySelector("#reset-baseline").addEventListener("click", () => {
  baseline = {role: latest.role, score: latest};
  renderScore(latest);
});
