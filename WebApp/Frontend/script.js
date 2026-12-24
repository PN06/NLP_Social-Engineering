// ============================================================================
// HỆ THỐNG GIAO DIỆN: SÁNG / TỐI / HỆ THỐNG (05:00–17:30 SÁNG, 17:31–04:59 TỐI)
// ============================================================================
const THEME_KEY = "se_detector_theme_pref_v1";
const THEME_LABELS = {
    light: "Sáng",
    dark: "Tối",
    auto: "Hệ thống"
};
let themeAutoTimer = null;

function getScheduledTheme() {
    const now = new Date();
    const totalMinutes = now.getHours() * 60 + now.getMinutes();
    return (totalMinutes >= 300 && totalMinutes <= 1050) ? "light" : "dark";
}

function getCurrentResolvedTheme() {
    return document.documentElement.getAttribute("data-theme") || "dark";
}

function applyThemePreference(pref) {
    const validPref = ["light", "dark", "auto"].includes(pref) ? pref : "auto";
    const resolved = validPref === "auto" ? getScheduledTheme() : validPref;

    document.documentElement.setAttribute("data-theme", resolved);
    document.documentElement.setAttribute("data-bs-theme", resolved);
    if (document.body) {
        document.body.setAttribute("data-theme", resolved);
    }

    const labelEl = document.getElementById("currentThemeLabel");
    if (labelEl) {
        labelEl.textContent = validPref === "auto"
            ? `Hệ thống (${resolved === "light" ? "Sáng" : "Tối"})`
            : THEME_LABELS[validPref];
    }

    document.querySelectorAll(".theme-dropdown-menu [data-theme-pref], .theme-btn[data-theme-pref]").forEach(item => {
        const isActive = item.getAttribute("data-theme-pref") === validPref;
        item.classList.toggle("active", isActive);
        const check = item.querySelector(".theme-check");
        if (check) check.classList.toggle("d-none", !isActive);
    });

    const chartsRow = document.getElementById("compareChartsRow");
    if (chartsRow && !chartsRow.classList.contains("d-none") && lastCompareData && lastCompareData.is_valid) {
        renderCompareCharts(getVisibleSupervisedModels());
    }
}

function setThemePreference(pref) {
    localStorage.setItem(THEME_KEY, pref);
    applyThemePreference(pref);
}

function initThemeSystem() {
    const savedPref = localStorage.getItem(THEME_KEY) || "auto";
    applyThemePreference(savedPref);

    if (themeAutoTimer) clearInterval(themeAutoTimer);
    themeAutoTimer = setInterval(() => {
        const currentPref = localStorage.getItem(THEME_KEY) || "auto";
        if (currentPref === "auto") {
            applyThemePreference("auto");
        }
    }, 60 * 1000);
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initThemeSystem);
} else {
    initThemeSystem();
}

let lastCompareData = null;
let lastScamIdx = -1;
let lastNormalIdx = -1;
let compareRiskChartInstance = null;
let compareTimeChartInstance = null;

const STATE_KEY = "se_detector_workspace_state_v1";

const API_BASE = (window.location.port === "5500" || window.location.protocol === "file:")
    ? "http://127.0.0.1:2711"
    : "";

function apiUrl(path) {
    return `${API_BASE}${path}`;
}

// ============================================================================
// 0. LƯU / KHÔI PHỤC TRẠNG THÁI (LOCALSTORAGE) & ẨN/HIỆN BẢNG SO SÁNH
// ============================================================================
function saveWorkspaceState() {
    const input = document.getElementById("inputText");
    const mode = document.getElementById("scanMode");
    const badge = document.getElementById("sampleBadge");
    const compareCard = document.getElementById("compareCard");
    if (!input || !mode) return;

    const state = {
        text: input.value || "",
        mode: mode.value || "single",
        badge: badge ? (badge.textContent || "") : "",
        compareData: lastCompareData || null,
        compareVisible: compareCard ? !compareCard.classList.contains("d-none") : false
    };
    try {
        localStorage.setItem(STATE_KEY, JSON.stringify(state));
    } catch (e) {
        console.warn("Không thể lưu trạng thái:", e);
    }
}

function loadWorkspaceState() {
    try {
        const raw = localStorage.getItem(STATE_KEY);
        if (!raw) return null;
        return JSON.parse(raw);
    } catch {
        return null;
    }
}

function ensureCompareToggleButton() {
    const compareBtn = document.getElementById("btnCompare");
    if (!compareBtn || document.getElementById("btnToggleCompareCard")) return;

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.id = "btnToggleCompareCard";
    toggleBtn.className = "btn btn-outline-primary ms-1 d-none";
    toggleBtn.textContent = "Ẩn bảng so sánh";
    toggleBtn.onclick = toggleCompareCard;
    compareBtn.insertAdjacentElement("afterend", toggleBtn);
}

function updateCompareToggleButton() {
    const toggleBtn = document.getElementById("btnToggleCompareCard");
    const compareCard = document.getElementById("compareCard");
    if (!toggleBtn || !compareCard) return;

    if (!lastCompareData) {
        toggleBtn.classList.add("d-none");
        return;
    }

    toggleBtn.classList.remove("d-none");
    const isHidden = compareCard.classList.contains("d-none");
    toggleBtn.textContent = isHidden ? "Hiện bảng so sánh" : "Ẩn bảng so sánh";
}

function toggleCompareCard() {
    const compareCard = document.getElementById("compareCard");
    if (!compareCard || !lastCompareData) return;

    compareCard.classList.toggle("d-none");
    updateCompareToggleButton();
    saveWorkspaceState();
}

// ============================================================================
// 0.1. BẢNG ÁNH XẠ 27 YẾU TỐ TRI THỨC MIỀN (KHỚP 100% BACKEND PYTHON)
// ============================================================================
const FACTOR_VI_MAP = {
    "G1_01_Fear_Threat": "Sợ hãi & Đe dọa trừng phạt",
    "G1_02_Greed_Incentive": "Tham lam & Lợi ích tài chính",
    "G1_03_Authority_Impersonation": "Quyền uy & Thẩm quyền",
    "G1_04_Scarcity": "Khan hiếm",
    "G1_05_Social_Proof": "Bằng chứng xã hội / Đám đông",
    "G1_06_Urgency": "Khẩn cấp & Áp lực thời gian",
    "G1_07_Curiosity": "Kích thích tò mò",
    "G1_08_Sympathy_Empathy": "Lòng trắc ẩn & Đồng cảm",
    "G1_09_Reciprocity": "Có đi có lại / Tri ân",
    "G1_10_Obligation_Commitment": "Cam kết & Nghĩa vụ",
    "G1_11_Trust_Rapport": "Tạo niềm tin & Thiện cảm",
    "G1_12_Secrecy_Isolation": "Cô lập & Giữ bí mật",
    "G1_13_Personalization_Targeting": "Cá nhân hóa & Nhắm mục tiêu",
    "G1_14_Loss_Aversion": "Ác cảm mất mát",
    "G1_15_Legitimacy_Cues": "Thủ tục hành chính / Pháp lý giả",
    "G1_16_Affection_Romance": "Tình cảm & Lãng mạn",
    "G2_17_Call_To_Action": "Động từ kêu gọi hành động (CTA)",
    "G2_18_Structural_Syntactic": "Mật độ dấu cảm thán / câu mệnh lệnh",
    "G2_19_Sensitive_Financial_Req": "Yêu cầu thông tin nhạy cảm / tài chính",
    "G2_20_Channel_Redirection": "Điều hướng kênh ngoài luồng (Zalo/Telegram)",
    "G2_21_Sentiment_Tone_Formality": "Sắc thái & Mức độ trang trọng bất thường",
    "G3_22_Text_Norm_Representation": "Đa dạng từ vựng / Biểu diễn văn bản",
    "G3_23_Linguistic_Noise_Evasion": "Chèn ký tự nhiễu né bộ lọc",
    "G3_24_URL_Contact_Attachment": "Liên kết (URL) / SĐT / Tệp đính kèm",
    "G3_25_Surface_Statistical": "Tỷ lệ chữ hoa, chữ số & ký tự đặc biệt",
    "G4_26_Attack_Scenario": "Kịch bản tấn công (tài chính / pháp lý / việc làm)",
    "G4_27_Impersonated_Entity_Channel": "Mạo danh tổ chức / thương hiệu"
};

function friendlyFactorName(raw) {
    let text = String(raw || "").trim();
    text = text.replace(/^Đòn bẩy:\s*/i, "");
    for (const [code, vi] of Object.entries(FACTOR_VI_MAP)) {
        if (text.includes(code)) {
            text = text.replace(code, vi);
        }
    }
    return text;
}

// ============================================================================
// 1. KHO DỮ LIỆU GỐC ĐỦ THỂ LOẠI (AN TOÀN & LỪA ĐẢO)
// ============================================================================
const NORMAL_BASE = [
    "Chào bạn, hôm nay lớp mình có học môn mạng máy tính không?",
    "Mình đã tải tài liệu bài giảng lên Google Drive rồi nhé.",
    "Chiều nay chúng ta gặp nhau ở thư viện để làm bài tập nhóm.",
    "Bạn nhớ mang laptop theo khi đến phòng thực hành nhé.",
    "Mình vừa hoàn thành báo cáo môn học và gửi cho trưởng nhóm.",
    "Tuần sau lớp mình có lịch kiểm tra giữa kỳ môn cơ sở dữ liệu.",
    "Bạn có thể gửi mình file PowerPoint của buổi thuyết trình hôm qua không?",
    "Mình đang tìm hiểu thêm về Python để hoàn thành bài tập lớn.",
    "Nhóm mình đã thống nhất được nội dung cho đồ án cuối kỳ.",
    "Hôm nay giảng viên có giao thêm bài tập về nhà trên lớp.",
    "Bạn có biết phòng thực hành máy tính nằm ở tầng mấy không?",
    "Cuối tuần này bạn có đi đánh cầu lông với nhóm không?",
    "Tối nay mình sẽ ôn lại phần đại số tuyến tính cho buổi kiểm tra.",
    "Sáng mai chúng ta hẹn nhau ở cổng trường lúc 7 giờ 30 nhé.",
    "Mình vừa đưa lại mã nguồn lên GitHub cho cả nhóm xem.",
    "Hôm nay thời tiết Nha Trang mát mẻ, thích hợp đi dạo biển.",
    "Bạn cho mình hỏi hạn nộp bài thực hành môn hệ điều hành là khi nào?",
    "Mình đã sửa xong lỗi giao diện trên trang web của nhóm rồi.",
    "Chiều mai lớp mình được nghỉ một tiết cuối để họp lớp.",
    "Cảm ơn bạn đã ghi chú bài giảng rất chi tiết giúp mình nhé."
];

const NORMAL_CONTEXT_PREFIX = [
    "Chào bạn, mình nhắn để trao đổi về việc học tập.",
    "Chào cả nhóm, mình thông báo tiến độ công việc hôm nay.",
    "Thông báo nhẹ từ lớp trưởng cho buổi học sắp tới.",
    "Mình gửi tin nhắn này để thống nhất lịch làm bài tập."
];

const NORMAL_CONTEXT_SUFFIX = [
    "Có gì các bạn phản hồi lại trong nhóm lớp nhé.",
    "Cảm ơn mọi người đã phối hợp rất nhiệt tình.",
    "Hẹn gặp lại các bạn ở phòng học đúng giờ.",
    "Chúc bạn một ngày học tập và làm việc hiệu quả."
];

const SCAM_BRANDS = ["VIETCOMBANK", "BIDV", "TECHCOMBANK", "MB BANK", "ACB", "MOMO", "ZALOPAY", "VNPOST", "CỤC THUẾ", "EVN"];
const SCAM_ACTIONS = [
    "xác minh ngay tại https://example.com/verify",
    "nhập mã OTP tại https://example.com/security",
    "cung cấp mã OTP và mật khẩu để hủy giao dịch",
    "gửi ảnh CCCD hai mặt và số thẻ ngân hàng",
    "liên hệ ngay admin qua Zalo để được mở khóa",
    "nhắn tin gấp cho chuyên viên qua Telegram",
    "thanh toán phí xác minh 500.000 đồng để nhận tiền",
    "truy cập w w w.example.com để cập nhật thông tin",
    "gửi mã O.T.P và C-C-C-D trước 17 giờ hôm nay",
    "nạp thêm 2.000.000 đồng để rút toàn bộ lợi nhuận"
];
const SCAM_THEMES = [
    "Tài khoản của bạn có dấu hiệu bị xâm nhập bất thường và sắp bị khóa!",
    "Chúc mừng bạn đã trúng thưởng 10.000.000 đồng từ chương trình tri ân 2026!",
    "Thông báo khẩn: Hồ sơ hoàn thuế 829102 sẽ bị hủy nếu không xử lý trong 2 giờ!",
    "Đơn hàng quốc tế đang bị tạm giữ tại kho do thiếu phí thông quan.",
    "Phát hiện giao dịch 5.000.000 đồng trái phép từ thiết bị lạ trên tài khoản của bạn!",
    "Bạn được chọn nhận khoản hỗ trợ đặc biệt 3.000.000 đồng, chỉ còn 2 suất cuối cùng!",
    "Hàng nghìn khách hàng đã nhận thưởng thành công, hãy hoàn tất thủ tục ngay hôm nay!",
    "Cảnh báo bảo mật: Thông tin định danh CCCD của bạn đang bị sử dụng trái phép!"
];

// ============================================================================
// 2. TỰ ĐỘNG SINH ĐỦ 70 AN TOÀN + 200 LỪA ĐẢO CHO TỪNG CHẾ ĐỘ
// ============================================================================
function buildNormalSingle70() {
    const out = [];
    for (let i = 0; i < 70; i++) {
        const base = NORMAL_BASE[i % NORMAL_BASE.length];
        out.push(i < NORMAL_BASE.length ? base : `${base} (${NORMAL_CONTEXT_SUFFIX[i % NORMAL_CONTEXT_SUFFIX.length]})`);
    }
    return out;
}

function buildScamSingle200() {
    const out = [];
    for (let i = 0; i < 200; i++) {
        const brand = SCAM_BRANDS[i % SCAM_BRANDS.length];
        const theme = SCAM_THEMES[Math.floor(i / SCAM_BRANDS.length) % SCAM_THEMES.length];
        const action = SCAM_ACTIONS[(i * 3 + Math.floor(i / 10)) % SCAM_ACTIONS.length];
        out.push(`${brand}: ${theme} Vui lòng ${action}!`);
    }
    return out;
}

function buildNormalDocument70(normalSingle) {
    const out = [];
    for (let i = 0; i < 70; i++) {
        const p = NORMAL_CONTEXT_PREFIX[i % NORMAL_CONTEXT_PREFIX.length];
        const s1 = normalSingle[i % normalSingle.length];
        const s2 = normalSingle[(i + 7) % normalSingle.length];
        const suf = NORMAL_CONTEXT_SUFFIX[(i + 2) % NORMAL_CONTEXT_SUFFIX.length];
        out.push(`${p} ${s1} ${s2} ${suf}`);
    }
    return out;
}

function buildScamDocument200(normalSingle, scamSingle) {
    const out = [];
    for (let i = 0; i < 200; i++) {
        const polite = normalSingle[(i * 5) % normalSingle.length];
        const scam1 = scamSingle[i];
        const scam2 = scamSingle[(i + 37) % scamSingle.length];
        out.push(`Kính gửi quý khách. ${polite} ${scam1} ${scam2}`);
    }
    return out;
}

function buildNormalBatch70(normalSingle) {
    const out = [];
    for (let i = 0; i < 70; i++) {
        out.push([
            normalSingle[i % normalSingle.length],
            normalSingle[(i + 13) % normalSingle.length],
            normalSingle[(i + 29) % normalSingle.length]
        ].join("\n"));
    }
    return out;
}

function buildScamBatch200(normalSingle, scamSingle) {
    const out = [];
    for (let i = 0; i < 200; i++) {
        out.push([
            normalSingle[(i * 3) % normalSingle.length],
            scamSingle[i],
            scamSingle[(i + 53) % scamSingle.length]
        ].join("\n"));
    }
    return out;
}

const NORMAL_SINGLE_70 = buildNormalSingle70();
const SCAM_SINGLE_200 = buildScamSingle200();

const NORMAL_DOCUMENT_70 = buildNormalDocument70(NORMAL_SINGLE_70);
const SCAM_DOCUMENT_200 = buildScamDocument200(NORMAL_SINGLE_70, SCAM_SINGLE_200);

const NORMAL_BATCH_70 = buildNormalBatch70(NORMAL_SINGLE_70);
const SCAM_BATCH_200 = buildScamBatch200(NORMAL_SINGLE_70, SCAM_SINGLE_200);

const MODEL_FRIENDLY_META = {
    hybrid_mlp: {
        shortName: "Hybrid MLP",
        plainProcess: "Hiểu cả ngữ nghĩa câu lẫn từ khóa/đặc trưng lừa đảo",
        techDetail: "SBERT (768d) + FastText (300d) + 27 đặc trưng → MLP"
    },
    tfidf: {
        shortName: "TF-IDF",
        plainProcess: "Chấm điểm theo tần suất các từ xuất hiện trong câu",
        techDetail: "TF-IDF → Logistic Regression"
    },
    sbert: {
        shortName: "SBERT",
        plainProcess: "Đọc hiểu ngữ nghĩa tổng thể của cả câu",
        techDetail: "Sentence Embedding (768d) → Logistic Regression"
    },
    fasttext: {
        shortName: "FastText",
        plainProcess: "Nhận diện cấu trúc từ, từ viết tắt và biến thể né lọc",
        techDetail: "Word Embedding (300d) → Logistic Regression"
    },
    knn: {
        shortName: "KNN",
        plainProcess: "So sánh với 7 tin nhắn giống nhất đã học",
        techDetail: "TF-IDF → KNN (Cosine, k=7)"
    },
    linear_svc: {
        shortName: "LinearSVC",
        plainProcess: "Phân tách tin nhắn bằng ranh giới tuyến tính",
        techDetail: "TF-IDF → LinearSVC"
    },
    svm_rbf: {
        shortName: "SVM",
        plainProcess: "Tìm ranh giới cong tối ưu phân tách lừa đảo và an toàn",
        techDetail: "Dense (1095d) → SVM (RBF Kernel)"
    },
    mlp: {
        shortName: "MLP",
        plainProcess: "Học mẫu tổng hợp bằng mạng nơ-ron nhiều lớp",
        techDetail: "Dense (1095d) → MLP"
    },
    cnn_1d: {
        shortName: "1D-CNN",
        plainProcess: "Quét cục bộ chuỗi đặc trưng để bắt mẫu tấn công",
        techDetail: "Dense (1095d) → 1D-CNN (Conv1d)"
    },
    kmeans: {
        shortName: "K-Means",
        plainProcess: "Tự gom tin nhắn thành 2 nhóm (chỉ để tham khảo)",
        techDetail: "Dense → K-Means (2 cụm, không giám sát)"
    }
};

function getModelMeta(m) {
    const preset = MODEL_FRIENDLY_META[m.key];
    if (preset) return preset;
    return {
        shortName: m.name || m.key,
        plainProcess: "Phân tích đặc trưng văn bản",
        techDetail: m.feature_info || ""
    };
}

function pickRandomIndex(length, lastIdx) {
    if (length <= 1) return 0;
    let idx = Math.floor(Math.random() * length);
    if (idx === lastIdx) idx = (idx + 1) % length;
    return idx;
}

async function parseJsonSafe(res) {
    const rawText = await res.text();
    if (!rawText) return {};
    try {
        return JSON.parse(rawText);
    } catch {
        return { detail: rawText };
    }
}

function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

// ============================================================================
// 3. ĐIỀN MẪU ĐÚNG THEO CHẾ ĐỘ ĐANG CHỌN
// ============================================================================
function fillSample() {
    const mode = document.getElementById("scanMode").value;
    const badge = document.getElementById("sampleBadge");
    const input = document.getElementById("inputText");

    let list = SCAM_SINGLE_200;
    let modeName = "Single";
    if (mode === "document") {
        list = SCAM_DOCUMENT_200;
        modeName = "Document";
    } else if (mode === "batch_list") {
        list = SCAM_BATCH_200;
        modeName = "Batch";
    }

    const idx = pickRandomIndex(list.length, lastScamIdx);
    lastScamIdx = idx;
    input.value = list[idx];
    badge.textContent = `Mẫu lừa đảo (${modeName} #${idx + 1}/${list.length})`;
    saveWorkspaceState();
}

function fillNormalSample() {
    const mode = document.getElementById("scanMode").value;
    const badge = document.getElementById("sampleBadge");
    const input = document.getElementById("inputText");

    let list = NORMAL_SINGLE_70;
    let modeName = "Single";
    if (mode === "document") {
        list = NORMAL_DOCUMENT_70;
        modeName = "Document";
    } else if (mode === "batch_list") {
        list = NORMAL_BATCH_70;
        modeName = "Batch";
    }

    const idx = pickRandomIndex(list.length, lastNormalIdx);
    lastNormalIdx = idx;
    input.value = list[idx];
    badge.textContent = `Mẫu an toàn (${modeName} #${idx + 1}/${list.length})`;
    saveWorkspaceState();
}

function clearInput() {
    document.getElementById("inputText").value = "";
    document.getElementById("sampleBadge").textContent = "";
    document.getElementById("resultCard").classList.add("d-none");
    document.getElementById("compareCard").classList.add("d-none");
    resetCompareCharts();
    lastCompareData = null;
    localStorage.removeItem(STATE_KEY);
    updateCompareToggleButton();
}

function badgeForLabel(label) {
    if (label === "Social_Engineering") return '<span class="badge bg-danger rounded-pill px-2">Lừa đảo</span>';
    if (label === "Normal") return '<span class="badge bg-success rounded-pill px-2">An toàn</span>';
    return '<span class="badge bg-secondary rounded-pill px-2">Không xác định</span>';
}

function plainVerdictAdvice(label, score01) {
    const pct = (Number(score01) || 0) * 100;
    if (label === "Social_Engineering") {
        if (pct >= 80) return "Rủi ro rất cao — tuyệt đối không bấm link, không chuyển tiền và không cung cấp OTP/CCCD.";
        return "Có dấu hiệu thao túng tâm lý hoặc giả mạo — hãy kiểm tra lại qua kênh chính thức trước khi làm theo.";
    }
    if (label === "Normal") {
        return "Không phát hiện dấu hiệu lừa đảo hay đòn bẩy tâm lý đáng ngờ.";
    }
    return "Nội dung quá ngắn hoặc chưa đủ ngữ cảnh để đánh giá chắc chắn.";
}

function formatRiskScore(score01) {
    const val = (Number(score01) || 0) * 100;
    return `${val.toFixed(1)}/100`;
}

function highlightTextWithEvidence(text, spans) {
    const rawText = String(text || "");
    if (!Array.isArray(spans) || spans.length === 0) {
        return escapeHtml(rawText);
    }

    const sortedSpans = [...spans]
        .filter(sp => typeof sp.start === "number" && typeof sp.end === "number" && sp.start >= 0 && sp.end <= rawText.length && sp.start < sp.end)
        .sort((a, b) => a.start - b.start);

    let html = "";
    let cursor = 0;

    for (const sp of sortedSpans) {
        if (sp.start < cursor) continue;
        if (sp.start > cursor) html += escapeHtml(rawText.slice(cursor, sp.start));
        const markClass = sp.source === "AI_Semantic" ? "evidence-semantic" : "evidence-lexicon";
        const factorTitle = escapeHtml(friendlyFactorName(sp.factor || "Yếu tố nghi ngờ"));
        const matchedSlice = escapeHtml(rawText.slice(sp.start, sp.end));
        html += `<mark class="${markClass}" title="${factorTitle}">${matchedSlice}</mark>`;
        cursor = sp.end;
    }

    if (cursor < rawText.length) html += escapeHtml(rawText.slice(cursor));
    return html;
}

// ============================================================================
// 4. HIỂN THỊ 4 NHÓM & THẺ KẾT QUẢ (TƯƠNG THÍCH CẢ SÁNG & TỐI)
// ============================================================================
function updateDynamicLegend(sentences) {
    const el = document.getElementById("evidenceLegend");
    if (!el) return;

    const list = Array.isArray(sentences) ? sentences : [];
    const seList = list.filter(s => s.label === "Social_Engineering");

    if (seList.length === 0) {
        el.innerHTML = `<span class="small text-success">✓ Không phát hiện cụm từ đáng ngờ nào trong văn bản.</span>`;
        return;
    }

    let hasLexicon = false;
    let hasSemantic = false;
    for (const s of seList) {
        for (const sp of (s.evidence_spans || [])) {
            if (sp.source === "AI_Semantic") hasSemantic = true;
            else hasLexicon = true;
        }
    }

    const parts = [];
    if (hasLexicon) {
        parts.push(`<span class="d-inline-flex align-items-center gap-1 small" style="color:var(--text-primary);"><span class="rounded-1" style="width:10px;height:10px;background:#eab308;display:inline-block;"></span>Từ khóa / dấu hiệu rủi ro</span>`);
    }
    if (hasSemantic) {
        parts.push(`<span class="d-inline-flex align-items-center gap-1 small" style="color:var(--text-primary);"><span class="rounded-1" style="width:10px;height:10px;background:#f43f5e;display:inline-block;"></span>Ngữ nghĩa thao túng AI</span>`);
    }

    el.innerHTML = parts.length > 0
        ? `<div class="d-flex flex-wrap align-items-center gap-3">${parts.join("")}</div>`
        : "";
}

function renderGroupBreakdown(groupAnalysis, label) {
    if (!groupAnalysis) return "";
    const allGroups = groupAnalysis.all_groups || [];
    const subsetLabel = groupAnalysis.subset_label || "∅";
    const isNormal = label === "Normal";

    if (allGroups.length === 0) return "";

    const barsHtml = `
        <div class="row g-3 mt-1">
            ${allGroups.map(g => {
                const isActive = !isNormal && g.active;
                const barColor = isNormal ? "var(--accent-emerald)" : (isActive ? "var(--accent-rose)" : "var(--border-strong)");
                const nameStyle = isActive ? "color:var(--text-primary);font-weight:600;" : "color:var(--text-secondary);";
                const scoreStyle = isActive ? "color:var(--accent-rose);font-weight:700;" : "color:var(--text-secondary);";
                return `
                    <div class="col-md-6">
                        <div class="d-flex justify-content-between align-items-center small mb-1">
                            <span style="${nameStyle}">${escapeHtml(g.name)}</span>
                            <span style="${scoreStyle}">${g.percent}/100</span>
                        </div>
                        <div class="rounded-pill overflow-hidden" style="height:6px;background:var(--border-hairline);">
                            <div style="width:${g.percent}%;height:100%;background:${barColor};border-radius:999px;transition:width 0.4s ease;"></div>
                        </div>
                    </div>
                `;
            }).join("")}
        </div>
    `;

    return `
        <div class="mt-3 p-3 rounded-3" style="background:var(--bg-elevated);border:1px solid var(--border-hairline);">
            <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-1">
                <span class="small fw-semibold" style="color:var(--text-primary);">Phân tích 4 nhóm đặc trưng (F1–F27)</span>
                <span class="small" style="color:var(--text-secondary);">Tổ hợp kích hoạt: <strong class="${isNormal ? 'text-success' : 'text-primary'}">${escapeHtml(subsetLabel)}</strong></span>
            </div>
            ${barsHtml}
        </div>
    `;
}

function renderSentenceBox(item, idx = null) {
    const isDanger = item.label === "Social_Engineering";
    const isSafe = item.label === "Normal";
    const accentColor = isDanger ? "var(--accent-rose)" : (isSafe ? "var(--accent-emerald)" : "var(--text-dim)");
    const borderColor = isDanger ? "var(--alert-danger-border)" : (isSafe ? "var(--alert-success-border)" : "var(--border-hairline)");
    const pct = Math.min(100, Math.max(0, (Number(item.risk_score) || 0) * 100));

    const spans = item.evidence_spans || [];
    const highlightedSentence = isDanger ? highlightTextWithEvidence(item.text, spans) : escapeHtml(item.text || "");

    const evidenceList = isDanger
        ? spans.map(sp => {
            const dotColor = sp.source === "AI_Semantic" ? "#f43f5e" : "#eab308";
            return `
                <div class="d-inline-flex align-items-center gap-1 px-2 py-1 rounded-2 small"
                     style="background:var(--bg-elevated);border:1px solid var(--border-hairline);color:var(--text-primary);">
                    <span class="rounded-circle" style="width:6px;height:6px;background:${dotColor};display:inline-block;"></span>
                    <strong>"${escapeHtml(sp.phrase)}"</strong>
                    <span style="color:var(--text-secondary);">→</span>
                    <span>${escapeHtml(friendlyFactorName(sp.factor))}</span>
                </div>
            `;
        }).join("")
        : "";

    const levers = isDanger
        ? (item.active_levers || [])
            .map(l => {
                const viName = friendlyFactorName(l.lever);
                return `<span class="px-2 py-1 rounded-2 small" style="background:var(--alert-warning-bg);border:1px solid var(--alert-warning-border);color:var(--alert-warning-text);">
                    ${escapeHtml(viName)} <strong>${(l.score * 100).toFixed(0)}</strong>
                </span>`;
            }).join("")
        : "";

    const labelPrefix = idx !== null
        ? `<span class="badge bg-primary me-1">Câu #${idx + 1}</span>`
        : "";

    return `
        <div class="p-3 mb-2 rounded-3" style="background:var(--bg-surface);border:1px solid ${borderColor};">
            <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-3">
                <div class="d-flex align-items-center gap-2">${labelPrefix}${badgeForLabel(item.label)}</div>
                <div class="d-flex align-items-center gap-2">
                    <div class="rounded-pill overflow-hidden" style="width:84px;height:7px;background:var(--border-hairline);">
                        <div style="width:${pct}%;height:100%;background:${accentColor};border-radius:999px;"></div>
                    </div>
                    <strong class="small ${isDanger ? 'text-danger' : (isSafe ? 'text-success' : 'text-secondary')}">
                        ${formatRiskScore(item.risk_score)}
                    </strong>
                </div>
            </div>

            <div class="mb-2 fs-6 lh-base" style="color:var(--text-primary);">${highlightedSentence}</div>
            <div class="small" style="color:${isDanger ? 'var(--accent-rose)' : 'var(--text-secondary)'};">
                ${escapeHtml(plainVerdictAdvice(item.label, item.risk_score))}
            </div>

            ${renderGroupBreakdown(item.group_analysis, item.label)}

            ${evidenceList ? `
                <div class="mt-3">
                    <div class="small mb-2" style="color:var(--text-secondary);">Dấu hiệu phát hiện trong câu</div>
                    <div class="d-flex flex-wrap gap-2">${evidenceList}</div>
                </div>
            ` : ""}

            ${levers ? `
                <div class="mt-3">
                    <div class="small mb-2" style="color:var(--text-secondary);">Đòn bẩy tâm lý chính</div>
                    <div class="d-flex flex-wrap gap-2">${levers}</div>
                </div>
            ` : ""}
        </div>
    `;
}

// ============================================================================
// 5. PHÂN TÍCH VĂN BẢN (/api/scan)
// ============================================================================
function sortAndRenderSentences(sentences) {
    if (!Array.isArray(sentences) || sentences.length === 0) return "";
    const totalSent = sentences.length;
    const seCount = sentences.filter(s => s.label === "Social_Engineering").length;

    if (totalSent === 1) {
        return renderSentenceBox(sentences[0], null);
    }

    const summaryBar = `<div class="small mb-2" style="color:var(--text-secondary);">
        Phát hiện <strong class="${seCount > 0 ? 'text-danger' : 'text-success'}">${seCount}/${totalSent}</strong> câu có dấu hiệu lừa đảo (ưu tiên hiển thị câu nguy hiểm lên trước).
    </div>`;

    const sorted = [...sentences].sort((a, b) => {
        if (a.label === "Social_Engineering" && b.label !== "Social_Engineering") return -1;
        if (a.label !== "Social_Engineering" && b.label === "Social_Engineering") return 1;
        return (Number(b.risk_score) || 0) - (Number(a.risk_score) || 0);
    });

    return summaryBar + sorted.map((s, i) => renderSentenceBox(s, i)).join("");
}

async function runScan() {
    const mode = document.getElementById("scanMode").value;
    const raw = document.getElementById("inputText").value.trim();
    const ipEl = document.getElementById("fixedIpInput");
    const clientIp = (ipEl && ipEl.value.trim()) ? ipEl.value.trim() : "127.0.0.1";
    if (!raw) return alert("Vui lòng nhập nội dung cần kiểm tra!");

    const btn = document.getElementById("btnScan");
    const oldText = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Đang phân tích...";

    lastCompareData = null;
    resetCompareCharts();
    const compareCard = document.getElementById("compareCard");
    if (compareCard) compareCard.classList.add("d-none");
    const compareBody = document.getElementById("compareBody");
    if (compareBody) compareBody.innerHTML = "";
    const compareSummary = document.getElementById("compareSummary");
    if (compareSummary) compareSummary.innerHTML = "";
    updateCompareToggleButton();
    saveWorkspaceState();

    const payload = { mode, client_ip: clientIp };
    if (mode === "batch_list") {
        payload.texts = raw.split("\n").map(s => s.trim()).filter(Boolean);
    } else {
        payload.text = raw;
    }

    try {
        const res = await fetch(apiUrl("/api/scan"), {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await parseJsonSafe(res);
        if (!res.ok) throw new Error(data.detail || `Lỗi hệ thống (HTTP ${res.status})`);

        document.getElementById("resultCard").classList.remove("d-none");
        document.getElementById("inferTime").textContent =
            `STT #${data.thu_tu_hien_thi} • ID Lưu trữ: #${data.ma_phien} • IP: ${data.dia_chi_ip} • ${data.inference_time_ms} ms`;

        let html = "";
        if (mode === "document") {
            const doc = data.results[0];
            const hasSeSentence = (doc.sentences || []).some(s => s.label === "Social_Engineering");
            const overallLabel = (doc.overall_label === "Social_Engineering" || hasSeSentence)
                ? "Social_Engineering"
                : doc.overall_label;
            const isDocDanger = overallLabel === "Social_Engineering";

            if ((doc.sentences || []).length > 1) {
                html += `<div class="alert ${isDocDanger ? 'alert-danger' : 'alert-success'} rounded-3 mb-2">
                    <div class="d-flex justify-content-between align-items-center flex-wrap gap-2">
                        <div><strong>Kết luận toàn văn bản:</strong> ${badgeForLabel(overallLabel)}</div>
                        <div class="small">
                            Rủi ro cao nhất: <strong>${formatRiskScore(doc.overall_risk_score)}</strong>
                            ${isDocDanger ? ` &bull; Tổ hợp: <strong>${escapeHtml(doc.combined_subset || "∅")}</strong>` : ""}
                        </div>
                    </div>
                </div>`;
            }
            html += sortAndRenderSentences(doc.sentences);
        } else {
            if (data.results.length > 1) {
                const hasSe = data.results.some(r => r.label === "Social_Engineering");
                const maxItem = data.results.reduce((prev, cur) =>
                    (Number(cur.risk_score) || 0) > (Number(prev.risk_score) || 0) ? cur : prev
                , data.results[0]);
                const overallLabel = hasSe ? "Social_Engineering" : maxItem.label;
                const isDanger = overallLabel === "Social_Engineering";

                html += `<div class="alert ${isDanger ? 'alert-danger' : 'alert-success'} rounded-3 mb-2">
                    <div class="d-flex justify-content-between align-items-center flex-wrap gap-2">
                        <div><strong>Kết luận toàn danh sách:</strong> ${badgeForLabel(overallLabel)}</div>
                        <div class="small">Rủi ro cao nhất: <strong>${formatRiskScore(maxItem.risk_score)}</strong></div>
                    </div>
                </div>`;
            }
            html += sortAndRenderSentences(data.results);
        }

        document.getElementById("resultContent").innerHTML = html;
        updateDynamicLegend(mode === "document" ? (data.results[0].sentences || []) : data.results);
        saveWorkspaceState();
        document.getElementById("resultCard").scrollIntoView({ behavior: "smooth", block: "nearest" });

        await Promise.all([loadStats(), loadHistory(false)]);
    } catch (err) {
        alert("Lỗi: " + err.message);
    } finally {
        btn.disabled = false;
        btn.textContent = oldText;
    }
}

// ============================================================================
// 6. BIỂU ĐỒ SO SÁNH TRỰC QUAN (CHART.JS)
// ============================================================================
function destroyCompareCharts() {
    if (compareRiskChartInstance) {
        compareRiskChartInstance.destroy();
        compareRiskChartInstance = null;
    }
    if (compareTimeChartInstance) {
        compareTimeChartInstance.destroy();
        compareTimeChartInstance = null;
    }
}

function resetCompareCharts() {
    destroyCompareCharts();
    const row = document.getElementById("compareChartsRow");
    if (row) row.classList.add("d-none");
    const btn = document.getElementById("btnToggleCharts");
    if (btn) btn.textContent = "Xem biểu đồ so sánh";
}

function getVisibleSupervisedModels() {
    if (!lastCompareData || !lastCompareData.is_valid) return [];
    const checkedKeys = new Set(
        Array.from(document.querySelectorAll(".cmp-filter-cb:checked")).map(el => el.value)
    );
    return (lastCompareData.models || [])
        .filter(m => m.key === "hybrid_mlp" || checkedKeys.has(m.key))
        .filter(m => m.key !== "kmeans");
}

function renderCompareCharts(supervisedModels) {
    const riskCanvas = document.getElementById("compareRiskChart");
    const timeCanvas = document.getElementById("compareTimeChart");
    if (!riskCanvas || !timeCanvas || typeof Chart === "undefined") return;

    destroyCompareCharts();
    if (!supervisedModels || supervisedModels.length === 0) return;

    const isLight = getCurrentResolvedTheme() === "light";
    const labels = supervisedModels.map(m => getModelMeta(m).shortName);
    const riskScores = supervisedModels.map(m => Number(Number(m.percent || 0).toFixed(1)));
    const timesMs = supervisedModels.map(m => Number(Number(m.inference_ms || 0).toFixed(2)));

    const gridColor = isLight ? "rgba(15, 23, 42, 0.08)" : "rgba(148, 163, 184, 0.16)";
    const tickColor = isLight ? "#475569" : "#cbd5e1";
    const yLabelColor = isLight ? "#0f172a" : "#f1f5f9";
    const tooltipBg = isLight ? "rgba(15, 23, 42, 0.92)" : "rgba(15, 23, 42, 0.96)";
    const tooltipText = "#f8fafc";

    compareRiskChartInstance = new Chart(riskCanvas.getContext("2d"), {
        type: "bar",
        data: {
            labels,
            datasets: [{
                label: "Điểm rủi ro (/100)",
                data: riskScores,
                backgroundColor: supervisedModels.map(m =>
                    m.label === "Social_Engineering" ? "rgba(244, 63, 94, 0.85)" : "rgba(16, 185, 129, 0.85)"
                ),
                borderColor: supervisedModels.map(m =>
                    m.key === "hybrid_mlp" ? "#2563eb" : (m.label === "Social_Engineering" ? "#e11d48" : "#059669")
                ),
                borderWidth: supervisedModels.map(m => (m.key === "hybrid_mlp" ? 2.5 : 1)),
                borderRadius: 6,
                barThickness: 18
            }]
        },
        options: {
            indexAxis: "y",
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: tooltipBg,
                    titleColor: tooltipText,
                    bodyColor: tooltipText,
                    callbacks: { label: ctx => ` Điểm rủi ro: ${ctx.parsed.x}/100` }
                }
            },
            scales: {
                x: { min: 0, max: 100, grid: { color: gridColor }, ticks: { color: tickColor, font: { size: 11 } } },
                y: { grid: { display: false }, ticks: { color: yLabelColor, font: { size: 11, weight: "600" } } }
            }
        }
    });

    compareTimeChartInstance = new Chart(timeCanvas.getContext("2d"), {
        type: "bar",
        data: {
            labels,
            datasets: [{
                label: "Thời gian (ms)",
                data: timesMs,
                backgroundColor: supervisedModels.map(m =>
                    m.key === "hybrid_mlp" ? "rgba(56, 189, 248, 0.85)" : "rgba(99, 102, 241, 0.72)"
                ),
                borderColor: supervisedModels.map(m =>
                    m.key === "hybrid_mlp" ? "#0284c7" : "#4f46e5"
                ),
                borderWidth: 1,
                borderRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: tooltipBg,
                    titleColor: tooltipText,
                    bodyColor: tooltipText,
                    callbacks: { label: ctx => ` ${ctx.parsed.y} ms` }
                }
            },
            scales: {
                x: { grid: { display: false }, ticks: { color: yLabelColor, font: { size: 10 } } },
                y: { beginAtZero: true, grid: { color: gridColor }, ticks: { color: tickColor, font: { size: 11 } } }
            }
        }
    });
}

function toggleCompareCharts() {
    const row = document.getElementById("compareChartsRow");
    const btn = document.getElementById("btnToggleCharts");
    if (!row || !btn) return;

    const isHidden = row.classList.contains("d-none");
    if (isHidden) {
        row.classList.remove("d-none");
        btn.textContent = "Ẩn biểu đồ";
        renderCompareCharts(getVisibleSupervisedModels());
        row.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } else {
        row.classList.add("d-none");
        btn.textContent = "Xem biểu đồ so sánh";
    }
}

// ============================================================================
// 7. SO SÁNH ĐA PHƯƠNG PHÁP (/api/compare)
// ============================================================================
function toggleCompareGlossary() {
    const panel = document.getElementById("compareGlossaryPanel");
    if (panel) panel.classList.toggle("d-none");
}

function toggleModelTechDetail(key) {
    const el = document.getElementById(`cmp-tech-${key}`);
    if (el) el.classList.toggle("d-none");
}

function ensureCompareHeaderLabels() {
    const body = document.getElementById("compareBody");
    if (!body) return;
    const table = body.closest("table");
    if (!table) return;
    const thead = table.querySelector("thead");
    if (!thead) return;
    thead.innerHTML = `
        <tr>
            <th>Mô hình</th>
            <th>Cách đánh giá (nhấn dòng xem kỹ thuật)</th>
            <th>Kết luận</th>
            <th>Điểm rủi ro</th>
            <th>So với chính</th>
            <th>Thời gian</th>
        </tr>
    `;
}

function renderCompareTable() {
    if (!lastCompareData || !lastCompareData.is_valid) return;

    ensureCompareHeaderLabels();

    const checkedKeys = new Set(
        Array.from(document.querySelectorAll(".cmp-filter-cb:checked")).map(el => el.value)
    );
    const visibleModels = lastCompareData.models.filter(m => m.key === "hybrid_mlp" || checkedKeys.has(m.key));

    const supervisedModels = visibleModels.filter(m => m.key !== "kmeans");
    const clusteringModels = visibleModels.filter(m => m.key === "kmeans");

    const mainModel = lastCompareData.models.find(m => m.key === "hybrid_mlp") || supervisedModels[0];
    const mainLabel = mainModel ? mainModel.label : lastCompareData.main_label;
    const mainPercent = mainModel ? Number(mainModel.percent || 0) : Number(lastCompareData.main_percent || 0);
    const mainMs = mainModel ? Number(mainModel.inference_ms || 0) : 0;
    const featMs = Number(lastCompareData.feature_extract_ms || 0);
    const totalMs = (featMs + mainMs).toFixed(2);

    const agreeCount = supervisedModels.filter(m => m.label === mainLabel).length;
    const supTotal = supervisedModels.length;
    const agreePct = supTotal > 0 ? Math.round((agreeCount / supTotal) * 1000) / 10 : 0;
    const alertCls = agreePct >= 80 ? "alert-success" : (agreePct >= 50 ? "alert-warning" : "alert-danger");
    const riskColor = mainLabel === "Social_Engineering" ? "text-danger" : "text-success";

    const clusterSection = clusteringModels.map(m => {
        const clusterNum = Number(m.percent) >= 50 ? "Cụm 2" : "Cụm 1";
        return `
            <div class="alert alert-light mt-2 mb-0 py-2 rounded-3">
                <div class="small">
                    <strong>Phân cụm tham khảo (K-Means):</strong> Tin nhắn rơi vào <strong>${clusterNum}</strong>
                    <span class="text-muted">— không giám sát, không tham gia bỏ phiếu kết luận lừa đảo/an toàn.</span>
                </div>
            </div>
        `;
    }).join("");

    document.getElementById("compareSummary").innerHTML = `
        <div class="row g-2 mb-2">
            <div class="col-6 col-md-3">
                <div class="p-2 rounded-3 h-100" style="background:var(--bg-elevated);border:1px solid var(--border-hairline);">
                    <div class="text-muted small">Mô hình chính</div>
                    <div class="fw-bold" style="color:var(--text-primary);">Hybrid MLP</div>
                </div>
            </div>
            <div class="col-6 col-md-3">
                <div class="p-2 rounded-3 h-100" style="background:var(--bg-elevated);border:1px solid var(--border-hairline);">
                    <div class="text-muted small">Kết luận</div>
                    <div class="mt-1">${badgeForLabel(mainLabel)}</div>
                </div>
            </div>
            <div class="col-6 col-md-3">
                <div class="p-2 rounded-3 h-100" style="background:var(--bg-elevated);border:1px solid var(--border-hairline);">
                    <div class="text-muted small">Điểm rủi ro</div>
                    <div class="fw-bold fs-6 ${riskColor}">${mainPercent.toFixed(1)}/100</div>
                </div>
            </div>
            <div class="col-6 col-md-3">
                <div class="p-2 rounded-3 h-100" style="background:var(--bg-elevated);border:1px solid var(--border-hairline);">
                    <div class="text-muted small">Tổng thời gian</div>
                    <div class="fw-bold" style="color:var(--text-primary);">${totalMs} ms</div>
                    <div class="text-muted" style="font-size: 0.72rem;">Trích đặc trưng ${featMs.toFixed(1)} + Dự đoán ${mainMs.toFixed(1)} ms</div>
                </div>
            </div>
        </div>

        <div class="alert ${alertCls} mb-2 py-2 rounded-3">
            <div class="d-flex justify-content-between align-items-center flex-wrap gap-1">
                <div class="small">
                    <strong>Độ đồng thuận mô hình phân loại: ${agreeCount}/${supTotal} (${agreePct}%)</strong>
                    cùng kết luận <strong>${mainLabel === "Social_Engineering" ? "Lừa đảo" : "An toàn"}</strong>
                </div>
                <button type="button" class="btn btn-sm btn-outline-secondary py-0 px-2" onclick="toggleCompareGlossary()">
                    Giải thích nhanh
                </button>
            </div>
        </div>

        ${clusterSection}

        <div id="compareGlossaryPanel" class="d-none mt-2 p-3 rounded-3 small" style="background:var(--bg-elevated);border:1px solid var(--border-hairline);color:var(--text-primary);">
            <div class="fw-semibold mb-1">Giải thích dễ hiểu</div>
            <ul class="mb-0 ps-3 text-muted">
                <li><strong style="color:var(--text-primary);">Điểm rủi ro (0–100):</strong> Điểm càng cao thì tin nhắn càng giống các mẫu lừa đảo đã học.</li>
                <li><strong style="color:var(--text-primary);">Hybrid MLP (Chính):</strong> Kết hợp hiểu nghĩa câu (SBERT), nhận diện từ biến thể né lọc (FastText) và 27 dấu hiệu tâm lý/kỹ thuật.</li>
                <li><strong style="color:var(--text-primary);">Các mô hình đối chiếu:</strong> Dùng để kiểm tra chéo; việc bỏ chọn bên trên sẽ tự tính lại tỷ lệ đồng thuận.</li>
                <li><strong style="color:var(--text-primary);">K-Means:</strong> Tự gom dữ liệu thành 2 cụm không dùng nhãn, chỉ mang tính tham khảo.</li>
            </ul>
        </div>
    `;

    document.getElementById("compareBody").innerHTML = visibleModels.map(m => {
        const isMain = m.key === "hybrid_mlp";
        const isCluster = m.key === "kmeans";
        const meta = getModelMeta(m);
        const clusterNum = Number(m.percent) >= 50 ? "Cụm 2" : "Cụm 1";

        const matchBadge = isMain
            ? `<span class="badge bg-primary">Chính</span>`
            : (isCluster
                ? `<span class="badge bg-secondary">Tham khảo</span>`
                : (m.matches_main
                    ? `<span class="badge bg-success">Giống</span>`
                    : `<span class="badge bg-warning text-dark">Khác</span>`));

        const resultCell = isCluster
            ? `<span class="badge bg-secondary">${clusterNum}</span>`
            : badgeForLabel(m.label);
        const riskCell = isCluster
            ? `<span class="text-muted">—</span>`
            : `<strong>${Number(m.percent).toFixed(1)}/100</strong>`;

        return `
            <tr class="${isMain ? "table-primary" : ""}" style="cursor:pointer;" onclick="toggleModelTechDetail('${escapeHtml(m.key)}')">
                <td>
                    <strong>${escapeHtml(meta.shortName)}</strong>
                    <div id="cmp-tech-${escapeHtml(m.key)}" class="d-none text-muted small mt-1">
                        <code>${escapeHtml(meta.techDetail)}</code>
                    </div>
                </td>
                <td class="small">${escapeHtml(meta.plainProcess)}</td>
                <td>${resultCell}</td>
                <td>${riskCell}</td>
                <td>${matchBadge}</td>
                <td class="small text-muted">${Number(m.inference_ms).toFixed(2)} ms</td>
            </tr>
        `;
    }).join("");

    const chartsRow = document.getElementById("compareChartsRow");
    if (chartsRow && !chartsRow.classList.contains("d-none")) {
        renderCompareCharts(supervisedModels);
    }
}

async function runCompare() {
    const raw = document.getElementById("inputText").value.trim();
    if (!raw) return alert("Vui lòng nhập nội dung cần so sánh!");

    const btn = document.getElementById("btnCompare");
    const oldText = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Đang so sánh...";

    try {
        const res = await fetch(apiUrl("/api/compare"), {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text: raw })
        });
        const data = await parseJsonSafe(res);
        if (!res.ok) throw new Error(data.detail || `Không thể so sánh các phương pháp (HTTP ${res.status})`);

        const cmp = data.comparison;
        lastCompareData = cmp;
        document.getElementById("compareCard").classList.remove("d-none");

        if (!cmp || !cmp.is_valid) {
            resetCompareCharts();
            document.getElementById("compareMeta").textContent = "Không xác định";
            document.getElementById("compareFilters").innerHTML = "";
            document.getElementById("compareSummary").innerHTML =
                `<div class="alert alert-light mb-0">Câu không hợp lệ để đối chiếu: ${escapeHtml((cmp && cmp.reason) || "Thiếu dữ liệu")}</div>`;
            document.getElementById("compareBody").innerHTML = "";
            updateCompareToggleButton();
            saveWorkspaceState();
            return;
        }

        const mainM = (cmp.models || []).find(m => m.key === "hybrid_mlp");
        const mainMs = mainM ? Number(mainM.inference_ms || 0) : 0;
        const totalMs = (Number(cmp.feature_extract_ms || 0) + mainMs).toFixed(2);
        document.getElementById("compareMeta").textContent =
            `Trích đặc trưng: ${cmp.feature_extract_ms} ms • Dự đoán: ${mainMs.toFixed(2)} ms • Tổng: ${totalMs} ms`;

        document.getElementById("compareFilters").innerHTML = cmp.models.map(m => {
            const isMain = m.key === "hybrid_mlp";
            const meta = getModelMeta(m);
            return `
                <label class="form-check form-check-inline mb-0 small">
                    <input class="form-check-input cmp-filter-cb" type="checkbox"
                        value="${escapeHtml(m.key)}" checked ${isMain ? "disabled" : ""}
                        onchange="renderCompareTable()">
                    <span class="form-check-label">${escapeHtml(meta.shortName)}</span>
                </label>
            `;
        }).join("");

        renderCompareTable();
        updateCompareToggleButton();
        saveWorkspaceState();
        document.getElementById("compareCard").scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (err) {
        alert("Lỗi: " + err.message);
    } finally {
        btn.disabled = false;
        btn.textContent = oldText;
    }
}

// ============================================================================
// 8. THỐNG KÊ & LỊCH SỬ HIỂN THỊ
// ============================================================================
async function loadStats() {
    try {
        const res = await fetch(apiUrl("/api/stats"));
        if (!res.ok) return;
        const { stats } = await parseJsonSafe(res);
        if (!stats) return;
        document.getElementById("statTotal").textContent = stats.tong_phien_quet;
        document.getElementById("statSE").textContent = stats.so_phien_lua_dao;
        document.getElementById("statNormal").textContent = stats.so_phien_an_toan;
        document.getElementById("statAuditTotal").textContent = stats.tong_dau_vet_luu_tru;
        document.getElementById("navAuditCount").textContent = stats.tong_dau_vet_luu_tru;
    } catch (err) {
        console.error(err);
    }
}

async function loadHistory(autoOpenLatest = false) {
    try {
        const res = await fetch(apiUrl("/api/history?limit=100"));
        if (!res.ok) return [];
        const { items } = await parseJsonSafe(res);
        const tbody = document.getElementById("historyBody");
        if (!tbody) return [];

        if (!items || items.length === 0) {
            tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-3">Chưa có văn bản nào trong danh sách.</td></tr>`;
            return [];
        }

        tbody.innerHTML = items.map(row => {
            const preview = row.NoiDungGoc.length > 40 ? row.NoiDungGoc.slice(0, 40) + "..." : row.NoiDungGoc;
            return `
                <tr class="history-row" style="cursor:pointer;" onclick="viewHistoryDetail(${row.MaPhien}, ${row.ThuTuHienThi})">
                    <td>
                        <strong>${row.ThuTuHienThi}</strong>
                        <div class="text-muted meta-sub">DB:#${row.MaPhien}</div>
                    </td>
                    <td title="${escapeHtml(row.NoiDungGoc)}">
                        ${escapeHtml(preview)}
                        <div class="text-muted meta-sub">IP: ${escapeHtml(row.DiaChiIP)}</div>
                    </td>
                    <td>${badgeForLabel(row.KetLuanChung)}</td>
                    <td><strong>${(row.DiemRuiRoCaoNhat * 100).toFixed(1)}/100</strong></td>
                    <td onclick="event.stopPropagation()">
                        <button type="button" class="btn btn-sm btn-outline-danger py-0 px-2"
                            title="Ẩn khỏi danh sách ngoài (vẫn lưu dấu vết DB)"
                            onclick="delHistory(${row.MaPhien})">&times;</button>
                    </td>
                </tr>
            `;
        }).join("");

        if (autoOpenLatest && items.length > 0) {
            const latest = items[items.length - 1];
            await viewHistoryDetail(latest.MaPhien, latest.ThuTuHienThi);
        }
        return items;
    } catch (err) {
        console.error(err);
        return [];
    }
}

async function viewHistoryDetail(maPhien, thuTuHienThi = null) {
    try {
        const auditEl = document.getElementById("auditModal");
        if (auditEl) {
            const modalInstance = bootstrap.Modal.getInstance(auditEl);
            if (modalInstance) modalInstance.hide();
        }

        const res = await fetch(apiUrl(`/api/history/${maPhien}`));
        if (!res.ok) return;
        const { data } = await parseJsonSafe(res);
        if (!data) return;

        document.getElementById("resultCard").classList.remove("d-none");
        const sttPrefix = thuTuHienThi ? `STT #${thuTuHienThi} • ` : "";
        document.getElementById("inferTime").textContent =
            `${sttPrefix}ID Lưu trữ: #${data.MaPhien} • IP: ${data.DiaChiIP} • ${data.ThoiGianQuet}`;

        const mappedSentences = (data.chi_tiet || []).map(c => ({
            text: c.NoiDungCau,
            label: c.NhanDuDoan,
            risk_score: c.DiemRuiRo,
            reason: c.LyDo,
            group_analysis: c.group_analysis || {
                subset_label: c.ToHopNhom || "∅",
                ranked_groups: [],
                all_groups: []
            },
            active_levers: c.DonBayTamLy || [],
            evidence_spans: c.evidence_spans || []
        }));

        let html = "";
        if (mappedSentences.length > 1) {
            const isDocDanger = data.KetLuanChung === "Social_Engineering";
            html += `<div class="alert ${isDocDanger ? 'alert-danger' : 'alert-success'} rounded-3 mb-2">
                <div class="d-flex justify-content-between align-items-center flex-wrap gap-2">
                    <div>
                        <strong>ID Lưu trữ #${data.MaPhien} (${escapeHtml(data.CheDoQuet)}):</strong> ${badgeForLabel(data.KetLuanChung)}
                    </div>
                    <div class="small">
                        Rủi ro cao nhất: <strong>${formatRiskScore(data.DiemRuiRoCaoNhat)}</strong>
                        ${isDocDanger ? ` &bull; Tổ hợp: <strong>${escapeHtml(data.ToHopDacTrung || "∅")}</strong>` : ""}
                    </div>
                </div>
            </div>`;
        }

        html += sortAndRenderSentences(mappedSentences);
        document.getElementById("resultContent").innerHTML = html;
        updateDynamicLegend(mappedSentences);

        document.getElementById("resultCard").scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (err) {
        console.error(err);
    }
}

// ============================================================================
// 9. QUẢN TRỊ XÓA LỊCH SỬ LƯU TRỮ (CHỈ DÀNH CHO ADMIN)
// ============================================================================
async function promptAdminKey() {
    const key = prompt("Yêu cầu quyền Admin để xóa vĩnh viễn lịch sử lưu trữ.\nNhập mật khẩu Admin:");
    if (!key || !key.trim()) return null;
    return key.trim();
}

function toggleAllAuditCheckboxes(masterCb) {
    document.querySelectorAll(".audit-item-cb").forEach(cb => {
        cb.checked = masterCb.checked;
    });
    updateAuditDeleteBtn();
}

function updateAuditDeleteBtn() {
    const checkedCount = document.querySelectorAll(".audit-item-cb:checked").length;
    const btn = document.getElementById("btnDeleteSelectedAudit");
    if (btn) {
        btn.disabled = checkedCount === 0;
        btn.textContent = checkedCount > 0 ? `Xóa đã chọn (${checkedCount})` : "Xóa đã chọn";
    }
}

async function deleteAuditItem(maPhien) {
    if (!confirm(`Xóa vĩnh viễn phiên lưu trữ #${maPhien} khỏi SQL Server?`)) return;
    const adminKey = await promptAdminKey();
    if (!adminKey) return;

    try {
        const res = await fetch(apiUrl(`/api/audit-trail/${maPhien}`), {
            method: "DELETE",
            headers: { "X-Admin-Key": adminKey }
        });
        const data = await parseJsonSafe(res);
        if (!res.ok) throw new Error(data.detail || `Không thể xóa (HTTP ${res.status})`);
        await Promise.all([loadStats(), loadHistory(false)]);
        await openAuditModal();
    } catch (err) {
        alert("Lỗi: " + err.message);
    }
}

async function deleteSelectedAudit() {
    const selectedIds = Array.from(document.querySelectorAll(".audit-item-cb:checked"))
        .map(cb => Number(cb.value));

    if (selectedIds.length === 0) return alert("Vui lòng tick chọn ít nhất 1 mục để xóa!");
    if (!confirm(`Xóa vĩnh viễn ${selectedIds.length} mục đã chọn khỏi SQL Server?`)) return;

    const adminKey = await promptAdminKey();
    if (!adminKey) return;

    try {
        for (const maPhien of selectedIds) {
            const res = await fetch(apiUrl(`/api/audit-trail/${maPhien}`), {
                method: "DELETE",
                headers: { "X-Admin-Key": adminKey }
            });
            const data = await parseJsonSafe(res);
            if (!res.ok) throw new Error(data.detail || `Lỗi xóa #${maPhien} (HTTP ${res.status})`);
        }
        await Promise.all([loadStats(), loadHistory(false)]);
        await openAuditModal();
    } catch (err) {
        alert("Lỗi: " + err.message);
    }
}

async function deleteAllAudit() {
    if (!confirm("CẢNH BÁO: Xóa vĩnh viễn TOÀN BỘ lịch sử lưu trữ trong SQL Server?")) return;
    const adminKey = await promptAdminKey();
    if (!adminKey) return;

    try {
        const res = await fetch(apiUrl("/api/audit-trail"), {
            method: "DELETE",
            headers: { "X-Admin-Key": adminKey }
        });
        const data = await parseJsonSafe(res);
        if (!res.ok) throw new Error(data.detail || `Không thể xóa (HTTP ${res.status})`);
        alert(data.message || "Đã xóa toàn bộ lịch sử lưu trữ.");
        await Promise.all([loadStats(), loadHistory(false)]);
        await openAuditModal();
    } catch (err) {
        alert("Lỗi: " + err.message);
    }
}

async function openAuditModal() {
    try {
        const res = await fetch(apiUrl("/api/audit-trail?limit=200"));
        if (!res.ok) return;
        const { items } = await parseJsonSafe(res);
        const tbody = document.getElementById("auditBody");
        if (!tbody) return;

        if (!items || items.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted py-3">Chưa có dấu vết nào trong cơ sở dữ liệu.</td></tr>`;
        } else {
            const toolbarRow = `
                <tr class="table-light">
                    <td colspan="7" class="py-2">
                        <div class="d-flex justify-content-between align-items-center flex-wrap gap-2">
                            <label class="form-check mb-0 small">
                                <input type="checkbox" class="form-check-input" onchange="toggleAllAuditCheckboxes(this)">
                                <span class="form-check-label fw-semibold">Chọn tất cả (${items.length})</span>
                            </label>
                            <div class="d-flex gap-2">
                                <button type="button" id="btnDeleteSelectedAudit" class="btn btn-sm btn-warning" disabled onclick="deleteSelectedAudit()">
                                    Xóa đã chọn
                                </button>
                                <button type="button" class="btn btn-sm btn-danger" onclick="deleteAllAudit()">
                                    Xóa tất cả (Admin)
                                </button>
                            </div>
                        </div>
                    </td>
                </tr>
            `;

            tbody.innerHTML = toolbarRow + items.map(row => {
                const statusBadge = row.DaXoa
                    ? `<span class="badge bg-secondary">Đã ẩn (${escapeHtml(row.ThoiGianXoa || "")})</span>`
                    : `<span class="badge bg-primary">Đang hiển thị</span>`;
                return `
                    <tr class="audit-row" style="cursor:pointer;" onclick="viewHistoryDetail(${row.MaPhien})">
                        <td class="text-nowrap" onclick="event.stopPropagation()">
                            <input type="checkbox" class="form-check-input audit-item-cb me-1" value="${row.MaPhien}" onchange="updateAuditDeleteBtn()">
                            <strong>#${row.MaPhien}</strong>
                        </td>
                        <td><code>${escapeHtml(row.DiaChiIP)}</code></td>
                        <td>${escapeHtml(row.NoiDungGoc)}</td>
                        <td>${badgeForLabel(row.KetLuanChung)}</td>
                        <td>${(row.DiemRuiRoCaoNhat * 100).toFixed(1)}/100</td>
                        <td class="small">${escapeHtml(row.ThoiGianQuet)}</td>
                        <td class="text-nowrap" onclick="event.stopPropagation()">
                            ${statusBadge}
                            <button type="button" class="btn btn-sm btn-outline-danger ms-1 py-0 px-2"
                                title="Xóa vĩnh viễn #${row.MaPhien} (Admin)"
                                onclick="deleteAuditItem(${row.MaPhien})">&times;</button>
                        </td>
                    </tr>
                `;
            }).join("");
        }

        const modal = bootstrap.Modal.getOrCreateInstance(document.getElementById("auditModal"));
        modal.show();
    } catch (err) {
        console.error(err);
    }
}

async function delHistory(maPhien) {
    try {
        const res = await fetch(apiUrl(`/api/history/${maPhien}`), { method: "DELETE" });
        if (!res.ok) {
            const errData = await parseJsonSafe(res);
            throw new Error(errData.detail || `Không thể xóa mục này (HTTP ${res.status})`);
        }
        await Promise.all([loadStats(), loadHistory(false)]);
    } catch (err) {
        alert("Lỗi: " + err.message);
    }
}

async function initDashboard(retries = 20) {
    const tbody = document.getElementById("historyBody");
    try {
        const health = await fetch(apiUrl("/api/health"));
        if (!health.ok) throw new Error("Backend chưa sẵn sàng");
        await loadStats();

        ensureCompareToggleButton();
        const saved = loadWorkspaceState();

        if (saved) {
            const input = document.getElementById("inputText");
            const mode = document.getElementById("scanMode");
            const badge = document.getElementById("sampleBadge");
            if (input && typeof saved.text === "string") input.value = saved.text;
            if (mode && saved.mode) mode.value = saved.mode;
            if (badge && saved.badge) badge.textContent = saved.badge;

            if (saved.compareData && saved.compareData.is_valid) {
                lastCompareData = saved.compareData;
                const cmp = lastCompareData;

                const mainM = (cmp.models || []).find(m => m.key === "hybrid_mlp");
                const mainMs = mainM ? Number(mainM.inference_ms || 0) : 0;
                const totalMs = (Number(cmp.feature_extract_ms || 0) + mainMs).toFixed(2);
                const metaEl = document.getElementById("compareMeta");
                if (metaEl) {
                    metaEl.textContent = `Trích đặc trưng: ${cmp.feature_extract_ms} ms • Dự đoán: ${mainMs.toFixed(2)} ms • Tổng: ${totalMs} ms`;
                }

                const filtersEl = document.getElementById("compareFilters");
                if (filtersEl) {
                    filtersEl.innerHTML = cmp.models.map(m => {
                        const isMain = m.key === "hybrid_mlp";
                        const meta = getModelMeta(m);
                        return `
                            <label class="form-check form-check-inline mb-0 small">
                                <input class="form-check-input cmp-filter-cb" type="checkbox"
                                    value="${escapeHtml(m.key)}" checked ${isMain ? "disabled" : ""}
                                    onchange="renderCompareTable()">
                                <span class="form-check-label">${escapeHtml(meta.shortName)}</span>
                            </label>
                        `;
                    }).join("");
                }

                renderCompareTable();
                const compareCard = document.getElementById("compareCard");
                if (compareCard) {
                    if (saved.compareVisible) compareCard.classList.remove("d-none");
                    else compareCard.classList.add("d-none");
                }
                updateCompareToggleButton();
            }
        }

        const inputEl = document.getElementById("inputText");
        if (inputEl && !inputEl.dataset.stateBound) {
            inputEl.addEventListener("input", saveWorkspaceState);
            inputEl.dataset.stateBound = "1";
        }
        const modeEl = document.getElementById("scanMode");
        if (modeEl && !modeEl.dataset.stateBound) {
            modeEl.addEventListener("change", saveWorkspaceState);
            modeEl.dataset.stateBound = "1";
        }

        await loadHistory(true);
    } catch (err) {
        if (tbody && retries > 0) {
            tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-3">Đang nạp mô hình và dữ liệu SQL Server... (${retries})</td></tr>`;
            setTimeout(() => initDashboard(retries - 1), 1000);
        } else if (tbody) {
            tbody.innerHTML = `<tr><td colspan="5" class="text-center text-danger py-3">Không kết nối được máy chủ. Vui lòng kiểm tra terminal đang chạy run.py.</td></tr>`;
        }
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => initDashboard());
} else {
    initDashboard();
}
