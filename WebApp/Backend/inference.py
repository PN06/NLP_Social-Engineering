# import importlib
# import importlib.util
# import json
# import re
# from pathlib import Path
# from typing import Any, Dict, List, Optional, Tuple, Union

# import joblib
# import numpy as np
# import torch
# import torch.nn as nn
# from sentence_transformers import SentenceTransformer
# from sklearn.preprocessing import normalize
# from underthesea import word_tokenize

# # ==============================================================================
# # 1. CẤU HÌNH ĐƯỜNG DẪN & NẠP TRỌNG SỐ TỪ backend/models/
# # ==============================================================================
# BACKEND_DIR = Path(__file__).resolve().parent
# MODELS_DIR  = BACKEND_DIR / "models"
# DEVICE      = "cuda" if torch.cuda.is_available() else "cpu"

# with open(MODELS_DIR / "deployment_config.json", "r", encoding="utf-8") as f:
#     CONFIG = json.load(f)

# CLASS_NAMES      = CONFIG["class_names"]
# NORMAL_IDX       = int(CONFIG["normal_class_index"])
# RISK_THRESHOLD   = float(CONFIG["optimal_risk_threshold"])
# FEATURE_NAMES_27 = CONFIG["feature_names_27"]
# LEVER_NAMES_16   = CONFIG["psychological_levers_16"]

# GROUP_NAMES = {
#     1: "Nhóm 1: Đòn bẩy tâm lý",
#     2: "Nhóm 2: Ngôn ngữ thúc ép",
#     3: "Nhóm 3: Dấu hiệu kỹ thuật",
#     4: "Nhóm 4: Ngữ cảnh & Mạo danh",
# }


# class HybridSE_MLP(nn.Module):
#     def __init__(self, input_dim: int, num_classes: int):
#         super().__init__()
#         self.net = nn.Sequential(
#             nn.Linear(input_dim, 256),
#             nn.BatchNorm1d(256),
#             nn.GELU(),
#             nn.Dropout(0.30),
#             nn.Linear(256, 64),
#             nn.BatchNorm1d(64),
#             nn.GELU(),
#             nn.Dropout(0.20),
#             nn.Linear(64, num_classes),
#         )

#     def forward(self, x: torch.Tensor) -> torch.Tensor:
#         return self.net(x)


# def _load_mlp_weights(filename: str, input_dim: int, num_classes: int) -> nn.Module:
#     model = HybridSE_MLP(input_dim=input_dim, num_classes=num_classes).to(DEVICE)
#     weight_path = MODELS_DIR / filename
#     try:
#         state = torch.load(weight_path, map_location=DEVICE, weights_only=True)
#     except TypeError:
#         state = torch.load(weight_path, map_location=DEVICE)
#     model.load_state_dict(state)
#     model.eval()
#     return model


# print(f"[AI] Đang nạp hệ thống Hybrid MLP trên {DEVICE.upper()}...")
# mlp_5class   = _load_mlp_weights("best_mlp_se_5class.pt", 1095, len(CLASS_NAMES))
# mlp_4groups  = _load_mlp_weights("multilabel_4groups_mlp.pt", 1068, 4)
# mlp_16levers = _load_mlp_weights("multilabel_16_levers_mlp.pt", 1068, 16)

# tfidf_vec   = joblib.load(MODELS_DIR / "tfidf_vec.pkl")
# scaler_27   = joblib.load(MODELS_DIR / "psych_scaler.pkl")
# sbert_model = SentenceTransformer(CONFIG["sbert_model"], device=DEVICE)

# # Nạp từ điển FastText rút gọn (~30MB) bằng joblib (không cần cài fasttext trên Windows)
# ft_pkl_path = MODELS_DIR / "ft_vocab_300d.pkl"
# ft_bin_path = MODELS_DIR / "cc.vi.300.bin"
# ft_vocab_dict: Optional[Dict[str, np.ndarray]] = None
# ft_model: Any = None

# if ft_pkl_path.exists():
#     ft_vocab_dict = joblib.load(ft_pkl_path)
# elif ft_bin_path.exists():
#     if importlib.util.find_spec("fasttext") is not None:
#         ft_lib = importlib.import_module("fasttext")
#         ft_model = ft_lib.load_model(str(ft_bin_path))
#     else:
#         raise RuntimeError(
#             "Máy Windows chưa cài thư viện 'fasttext' nên không đọc trực tiếp được 'cc.vi.300.bin'. "
#             "Hãy tải tệp rút gọn 'ft_vocab_300d.pkl' (~30MB) từ Google Colab và đặt vào 'backend/models/'."
#         )
# else:
#     raise FileNotFoundError(
#         f"Không tìm thấy 'ft_vocab_300d.pkl' trong '{MODELS_DIR}'. "
#         "Hãy tải tệp 'ft_vocab_300d.pkl' từ Google Colab đặt vào thư mục này."
#     )

# print("[AI] Đã nạp hoàn tất SBERT, FastText, Scaler và 3 nhánh MLP!")

# # ==============================================================================
# # 2. TỪ ĐIỂN TRI THỨC MIỀN & TRÍCH XUẤT ĐẶC TRƯNG HỢP NHẤT 1095 CHIỀU
# # ==============================================================================
# def _wb(pattern: str) -> str:
#     """Bọc biên từ an toàn cho tiếng Việt có dấu và ký hiệu tiền tệ."""
#     return rf"(?<!\w)(?:{pattern})(?!\w)"


# LEXICON_16 = [
#     _wb(r"khóa tài khoản|đình chỉ|phong tỏa|truy tố|khởi kiện|phạt|cảnh sát|công an|tòa án|mất tiền|bị hack|xâm nhập"),
#     _wb(r"trúng thưởng|nhận quà|miễn phí|hoàn tiền|lãi suất|lợi nhuận|hoa hồng|tặng|voucher|triệu đồng|usd|\$"),
#     _wb(r"ngân hàng|vietcombank|bidv|techcombank|mb|agribank|cục thuế|bộ công an|chính phủ|giám đốc|admin|cskh"),
#     _wb(r"số lượng có hạn|chỉ còn|duy nhất|suất cuối|hết hạn|cuối cùng"),
#     _wb(r"hàng nghìn người|nhiều khách hàng|đã nhận|cộng đồng|ai cũng"),
#     _wb(r"khẩn cấp|ngay lập tức|trong vòng 24h|trong 2 giờ|gấp|ngay bây giờ|hôm nay|sắp hết hạn"),
#     _wb(r"bật mí|bí mật|xem ngay ai|bạn có biết|kiểm tra ngay ai"),
#     _wb(r"cứu giúp|hoàn cảnh|khó khăn|bệnh hiểm nghèo|quyên góp|ủng hộ|từ thiện"),
#     _wb(r"tri ân|đền đáp|cảm ơn quý khách|quà tri ân|ưu đãi dành riêng"),
#     _wb(r"đã đăng ký|theo thỏa thuận|cam kết|nghĩa vụ|bắt buộc xác nhận"),
#     _wb(r"đối tác|bảo mật tuyệt đối|uy tín|đảm bảo 100%|chứng nhận"),
#     _wb(r"giữ bí mật|không chia sẻ|tuyệt mật|chỉ mình bạn|đừng nói với ai"),
#     _wb(r"kính gửi quý khách|chào bạn|tài khoản của bạn|số điện thoại của bạn|mã khách hàng"),
#     _wb(r"mất quyền lợi|hủy gói|thu hồi|bị xóa|mất vĩnh viễn|ngừng cung cấp"),
#     _wb(r"mã hồ sơ|số quyết định|thông báo số|công văn|biên lai|mã giao dịch"),
#     _wb(r"anh yêu|em yêu|tình cảm|kết bạn|làm quen|nhớ em|nhớ anh|tri kỷ"),
# ]

# PAT_CTA_VERBS      = _wb(r"nhấp vào|truy cập|bấm vào|click|xác minh|đăng nhập|cập nhật|tải về|gửi lại")
# PAT_SENSITIVE_INFO = _wb(r"otp|mật khẩu|password|pin|cccd|cmnd|số thẻ|cvv|số tài khoản|chuyển khoản")
# PAT_OUT_OF_BAND    = _wb(r"zalo|telegram|whatsapp|viber|messenger|liên hệ qua số")
# PAT_TECH_ARTIFACTS = r"https?://\S+|www\.\S+|\b0\d{9,10}\b|\b\d{9,16}\b"
# PAT_IMPERSONATION  = _wb(r"vietcombank|bidv|techcombank|mb|acb|tpbank|momo|zalopay|vnpost|giao hàng|công an|thuế|evn")

# EXTRA_EVIDENCE_PATTERNS: List[Tuple[str, str]] = [
#     ("Hành động thúc ép", PAT_CTA_VERBS),
#     ("Yêu cầu thông tin nhạy cảm", PAT_SENSITIVE_INFO),
#     ("Điều hướng kênh ngoài", PAT_OUT_OF_BAND),
#     ("Liên kết / SĐT đáng ngờ", PAT_TECH_ARTIFACTS),
#     ("Mạo danh cơ quan / Ngân hàng", PAT_IMPERSONATION),
# ]

# VALID_VOWELS = set("aeiouyăâêôơưáàảãạắằẳẵặấầẩẫậéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")
# ZERO_VEC_300 = np.zeros(300, dtype=np.float32)


# def extract_27_realtime(text: str) -> np.ndarray:
#     s = str(text)
#     s_low = s.lower()
#     feats = np.zeros(27, dtype=np.float32)

#     # Nhóm 1 (0..15): 16 đòn bẩy tâm lý
#     for i, pat in enumerate(LEXICON_16):
#         feats[i] = float(len(re.findall(pat, s_low)))

#     # Nhóm 2 (16..20): 5 đặc trưng ngôn ngữ thúc ép & hành vi yêu cầu
#     feats[16] = float(len(re.findall(PAT_CTA_VERBS, s_low)))
#     feats[17] = float(s.count("!") + s.count("?")) / max(len(s.split()), 1)
#     feats[18] = float(len(re.findall(PAT_SENSITIVE_INFO, s_low)))
#     feats[19] = float(len(re.findall(PAT_OUT_OF_BAND, s_low)))
#     feats[20] = float(sum(1 for c in s if c.isupper())) / max(len(s), 1)

#     # Nhóm 3 (21..24): 4 đặc trưng kỹ thuật & né tránh
#     feats[21] = float(len(re.findall(r"\d+", s))) / max(len(s.split()), 1)
#     feats[22] = float(len(re.findall(r"\b[a-zA-Z0-9][\.\-\_\*][a-zA-Z0-9]\b", s)))
#     feats[23] = float(len(re.findall(PAT_TECH_ARTIFACTS, s_low)))
#     feats[24] = float(len(s)) / 500.0

#     # Nhóm 4 (25..26): 2 đặc trưng ngữ cảnh & mạo danh
#     feats[25] = 1.0 if (feats[0:16].sum() > 0 and feats[23] > 0) else 0.0
#     feats[26] = float(len(re.findall(PAT_IMPERSONATION, s_low)))

#     return feats


# def extract_fused_1095_batch(texts: List[str]) -> np.ndarray:
#     cleaned = []
#     for t in texts:
#         s = re.sub(r"\b([a-zA-Z0-9])[\.\-\_\*](?=[a-zA-Z0-9]\b)", r"\1", str(t))
#         words = s.split()
#         if len(words) > 300:
#             s = " ".join(words[:300])
#         cleaned.append(word_tokenize(s, format="text"))

#     # 1. SBERT (768d)
#     sbert_emb = sbert_model.encode(cleaned, batch_size=64, show_progress_bar=False)
#     sbert_n = normalize(sbert_emb, norm="l2")

#     # 2. FastText TF-IDF Weighted (300d)
#     tfidf_mat = tfidf_vec.transform(cleaned)
#     vocab = tfidf_vec.get_feature_names_out()
#     ft_emb = np.zeros((len(cleaned), 300), dtype=np.float32)

#     for i in range(len(cleaned)):
#         row = tfidf_mat[i]
#         w_sum = 0.0
#         for col_idx, weight in zip(row.indices, row.data):
#             word = vocab[col_idx]
#             if ft_vocab_dict is not None:
#                 raw_vec = ft_vocab_dict.get(word)
#                 vec = np.asarray(raw_vec, dtype=np.float32) if raw_vec is not None else ZERO_VEC_300
#             else:
#                 vec = np.asarray(ft_model.get_word_vector(word), dtype=np.float32)
#             ft_emb[i] += float(weight) * vec
#             w_sum += float(weight)
#         if w_sum > 0:
#             ft_emb[i] /= w_sum
#     ft_n = normalize(ft_emb, norm="l2")

#     # 3. 27 Đặc trưng tri thức miền (27d)
#     raw_27 = np.vstack([extract_27_realtime(t) for t in texts])
#     psych_n = scaler_27.transform(raw_27)

#     return np.hstack([sbert_n, ft_n, psych_n]).astype(np.float32)


# # ==============================================================================
# # 3. BỘ LỌC CÂU VÔ NGHĨA, TRÍCH XUẤT BẰNG CHỨNG XAI & HÀM QUÉT ĐA CHẾ ĐỘ
# # ==============================================================================
# def validate_meaningful_sentence(text: str) -> Tuple[bool, str]:
#     if not text or not str(text).strip():
#         return False, "Chuỗi rỗng"

#     s = str(text).strip()
#     s_clean = re.sub(r"https?://\S+|www\.\S+|\S+@\S+", " link ", s)
#     compact = s_clean.replace(" ", "")

#     letters = [c.lower() for c in compact if c.isalpha()]
#     if len(letters) < 4 or (len(letters) / max(len(compact), 1)) < 0.35:
#         return False, "Chuỗi toàn số hoặc ký tự đặc biệt (VD: 1,2,3,4,5,6)"

#     letters_joined = "".join(letters)
#     if re.search(r"(.)\1{3,}", letters_joined) or (len(set(letters_joined)) <= 2 and len(letters_joined) >= 5):
#         return False, "Chuỗi lặp ký tự vô nghĩa (VD: aaaa)"

#     tokens = re.findall(r"[a-zA-ZÀ-ỹ]+", s_clean.lower())
#     if len(tokens) < 2:
#         return False, "Câu quá ngắn (dưới 2 từ)"
#     if (sum(len(w) for w in tokens) / len(tokens)) <= 1.5:
#         return False, "Chuỗi ký tự đơn rời rạc (VD: a f b c e)"

#     valid_syllables = [w for w in tokens if any(ch in VALID_VOWELS for ch in w)]
#     if len(valid_syllables) / len(tokens) < 0.5:
#         return False, "Từ ngữ sai cấu trúc âm tiết / gõ ngẫu nhiên"

#     return True, "Hợp lệ"


# def format_group_combination(group_probs: np.ndarray, threshold: float = 0.50) -> Dict[str, Any]:
#     all_groups = sorted(
#         [
#             {
#                 "group_id": i + 1,
#                 "name": GROUP_NAMES[i + 1],
#                 "score": round(float(group_probs[i]), 4),
#                 "percent": round(float(group_probs[i]) * 100, 1),
#                 "active": bool(group_probs[i] >= threshold),
#             }
#             for i in range(4)
#         ],
#         key=lambda x: x["score"],
#         reverse=True,
#     )

#     ranked_groups = [g for g in all_groups if g["active"]]
#     active_ids = sorted(g["group_id"] for g in ranked_groups)

#     if not ranked_groups:
#         return {
#             "active_subset": [],
#             "subset_label": "∅ (Không dính yếu tố nào)",
#             "detailed_label": "∅ (Không kích hoạt nhóm nào)",
#             "balance_type": "Không kích hoạt",
#             "ranked_groups": [],
#             "all_groups": all_groups,
#         }

#     scores = [g["score"] for g in ranked_groups]
#     if len(active_ids) == 1:
#         balance_type = "Dính đơn nhóm"
#     elif (max(scores) - min(scores)) <= 0.12:
#         balance_type = "Dính đồng đều giữa các nhóm"
#     else:
#         balance_type = "Dính nhiều nhóm (bên nhiều bên ít)"

#     detailed_label = " + ".join(f"{g['name']} ({g['percent']}%)" for g in ranked_groups)

#     return {
#         "active_subset": active_ids,
#         "subset_label": "{" + ", ".join(map(str, active_ids)) + "}",
#         "detailed_label": detailed_label,
#         "balance_type": balance_type,
#         "ranked_groups": ranked_groups,
#         "all_groups": all_groups,
#     }


# def _merge_overlapping_spans(spans: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
#     """Gộp hoặc loại bỏ các vùng tô sáng chồng chéo để không làm vỡ chuỗi HTML."""
#     if not spans:
#         return []
#     spans.sort(key=lambda x: (x["start"], -(x["end"] - x["start"])))
#     merged = [spans[0]]
#     for cur in spans[1:]:
#         prev = merged[-1]
#         if cur["start"] >= prev["end"]:
#             merged.append(cur)
#         elif cur["end"] > prev["end"] and prev["source"] == "AI_Semantic" and cur["source"] == "Lexicon":
#             merged[-1] = cur
#     return merged


# def _is_covered_by_spans(start: int, end: int, spans: List[Dict[str, Any]]) -> bool:
#     return any(sp["start"] <= start and end <= sp["end"] for sp in spans)


# def extract_evidence_spans(
#     text: str,
#     risk_score: float,
#     risk_threshold: float = RISK_THRESHOLD,
# ) -> List[Dict[str, Any]]:
#     """Chỉ ra chính xác các cụm từ & yếu tố trong câu dẫn đến kết luận lừa đảo."""
#     raw_spans: List[Dict[str, Any]] = []

#     # 1. Quét theo 16 đòn bẩy tâm lý
#     for idx, pat in enumerate(LEXICON_16):
#         lever_name = LEVER_NAMES_16[idx]
#         for m in re.finditer(pat, text, flags=re.IGNORECASE):
#             raw_spans.append({
#                 "start": m.start(),
#                 "end": m.end(),
#                 "phrase": text[m.start():m.end()],
#                 "factor": f"Đòn bẩy: {lever_name}",
#                 "source": "Lexicon",
#                 "impact": 1.0,
#             })

#     # 2. Quét theo các dấu hiệu hành vi, kỹ thuật và mạo danh (Nhóm 2, 3, 4)
#     for factor_label, pat in EXTRA_EVIDENCE_PATTERNS:
#         for m in re.finditer(pat, text, flags=re.IGNORECASE):
#             raw_spans.append({
#                 "start": m.start(),
#                 "end": m.end(),
#                 "phrase": text[m.start():m.end()],
#                 "factor": factor_label,
#                 "source": "Lexicon",
#                 "impact": 1.0,
#             })

#     # 3. Dùng kỹ thuật Che từ (Occlusion XAI) cho các từ chưa nằm trong từ điển
#     if risk_score >= risk_threshold:
#         token_matches = [
#             m for m in re.finditer(r"[0-9a-zA-ZÀ-ỹ]+(?:[._-][0-9a-zA-ZÀ-ỹ]+)*", text)
#             if len(m.group(0)) >= 2 and not _is_covered_by_spans(m.start(), m.end(), raw_spans)
#         ]
#         if 1 <= len(token_matches) <= 45:
#             masked_texts = [
#                 text[:m.start()] + " " + text[m.end():]
#                 for m in token_matches
#             ]
#             X_masked = extract_fused_1095_batch(masked_texts)
#             with torch.no_grad():
#                 probs_masked = torch.softmax(
#                     mlp_5class(torch.tensor(X_masked, dtype=torch.float32).to(DEVICE)),
#                     dim=-1,
#                 ).cpu().numpy()
#             masked_risks = 1.0 - probs_masked[:, NORMAL_IDX]

#             for m, m_risk in zip(token_matches, masked_risks):
#                 drop = float(risk_score - m_risk)
#                 if drop >= 0.08:
#                     raw_spans.append({
#                         "start": m.start(),
#                         "end": m.end(),
#                         "phrase": text[m.start():m.end()],
#                         "factor": f"Ngữ nghĩa thao túng (giảm {drop * 100:.1f}% rủi ro nếu bỏ từ này)",
#                         "source": "AI_Semantic",
#                         "impact": round(drop, 4),
#                     })

#     return _merge_overlapping_spans(raw_spans)


# def scan_texts(
#     inputs: Union[str, List[str]],
#     mode: str = "single",
#     risk_threshold: float = RISK_THRESHOLD,
#     group_threshold: float = 0.50,
#     lever_threshold: float = 0.45,
# ) -> List[Dict[str, Any]]:
#     if isinstance(inputs, str):
#         if mode == "document":
#             sub_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", inputs.strip()) if s.strip()]
#             items = sub_sents if sub_sents else [inputs]
#         else:
#             items = [inputs]
#     else:
#         items = list(inputs)

#     results: List[Any] = [None] * len(items)
#     valid_indices: List[int] = []
#     valid_texts: List[str] = []

#     for idx, txt in enumerate(items):
#         is_valid, reason = validate_meaningful_sentence(txt)
#         if not is_valid:
#             results[idx] = {
#                 "text": txt,
#                 "label": "KhongXacDinh",
#                 "reason": reason,
#                 "risk_score": 0.0,
#                 "group_analysis": format_group_combination(np.zeros(4)),
#                 "active_levers": [],
#                 "evidence_spans": [],
#             }
#         else:
#             valid_indices.append(idx)
#             valid_texts.append(txt)

#     if valid_texts:
#         X_1095 = extract_fused_1095_batch(valid_texts)
#         X_t = torch.tensor(X_1095, dtype=torch.float32).to(DEVICE)

#         with torch.no_grad():
#             probs_5 = torch.softmax(mlp_5class(X_t), dim=-1).cpu().numpy()
#             risk_scores = 1.0 - probs_5[:, NORMAL_IDX]
#             g4_probs = torch.sigmoid(mlp_4groups(X_t[:, :1068])).cpu().numpy()
#             l16_probs = torch.sigmoid(mlp_16levers(X_t[:, :1068])).cpu().numpy()

#         for row_i, orig_idx in enumerate(valid_indices):
#             r_score = float(risk_scores[row_i])
#             g_info = format_group_combination(g4_probs[row_i], threshold=group_threshold)
#             active_levers = [
#                 {"lever": LEVER_NAMES_16[j], "score": round(float(l16_probs[row_i, j]), 4)}
#                 for j in range(16)
#                 if l16_probs[row_i, j] >= lever_threshold
#             ]
#             active_levers.sort(key=lambda x: x["score"], reverse=True)

#             if r_score >= risk_threshold:
#                 label = "Social_Engineering"
#                 if g_info["active_subset"]:
#                     reason = f"Tấn công tổ hợp {g_info['subset_label']} ({g_info['balance_type']})"
#                 else:
#                     reason = "Không khớp từ khóa cố định (∅) nhưng ngữ nghĩa câu (SBERT) có dấu hiệu thao túng"
#             else:
#                 label = "Normal"
#                 reason = "Văn bản an toàn"

#             evidence_spans = (
#                 extract_evidence_spans(items[orig_idx], r_score, risk_threshold)
#                 if r_score >= risk_threshold
#                 else []
#             )

#             results[orig_idx] = {
#                 "text": items[orig_idx],
#                 "label": label,
#                 "reason": reason,
#                 "risk_score": round(r_score, 4),
#                 "group_analysis": g_info,
#                 "active_levers": active_levers,
#                 "evidence_spans": evidence_spans,
#             }

#     if isinstance(inputs, str) and mode == "document":
#         valid_res = [r for r in results if r["label"] != "KhongXacDinh"]
#         if not valid_res:
#             return [{
#                 "document": inputs,
#                 "overall_label": "KhongXacDinh",
#                 "overall_risk_score": 0.0,
#                 "combined_subset": "∅",
#                 "combined_groups": [],
#                 "sentences": results,
#             }]

#         group_max_map: Dict[int, Dict[str, Any]] = {}
#         for r in valid_res:
#             for g in r["group_analysis"].get("ranked_groups", []):
#                 gid = g["group_id"]
#                 if gid not in group_max_map or g["score"] > group_max_map[gid]["score"]:
#                     group_max_map[gid] = g

#         combined_groups = sorted(group_max_map.values(), key=lambda x: x["score"], reverse=True)
#         union_g = sorted(group_max_map.keys())
#         max_r = max(r["risk_score"] for r in valid_res)

#         return [{
#             "document": inputs,
#             "overall_label": "Social_Engineering" if max_r >= risk_threshold else "Normal",
#             "overall_risk_score": round(max_r, 4),
#             "combined_subset": "{" + ", ".join(map(str, union_g)) + "}" if union_g else "∅",
#             "combined_groups": combined_groups,
#             "sentences": results,
#         }]

#     return results


import importlib
import importlib.util
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import joblib
import numpy as np
import torch
import torch.nn as nn
from sentence_transformers import SentenceTransformer
from sklearn.preprocessing import normalize
from underthesea import word_tokenize

# ==============================================================================
# 1. CẤU HÌNH ĐƯỜNG DẪN & NẠP TRỌNG SỐ TỪ backend/models/
# ==============================================================================
BACKEND_DIR = Path(__file__).resolve().parent
MODELS_DIR  = BACKEND_DIR / "models"
DEVICE      = "cuda" if torch.cuda.is_available() else "cpu"

with open(MODELS_DIR / "deployment_config.json", "r", encoding="utf-8") as f:
    CONFIG = json.load(f)

CLASS_NAMES      = CONFIG["class_names"]
NORMAL_IDX       = int(CONFIG["normal_class_index"])
RISK_THRESHOLD   = float(CONFIG["optimal_risk_threshold"])
FEATURE_NAMES_27 = CONFIG["feature_names_27"]
LEVER_NAMES_16   = CONFIG["psychological_levers_16"]

GROUP_NAMES = {
    1: "Nhóm 1: Đòn bẩy tâm lý",
    2: "Nhóm 2: Ngôn ngữ thúc ép",
    3: "Nhóm 3: Dấu hiệu kỹ thuật",
    4: "Nhóm 4: Ngữ cảnh & Mạo danh",
}


class HybridSE_MLP(nn.Module):
    def __init__(self, input_dim: int, num_classes: int):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, 256),
            nn.BatchNorm1d(256),
            nn.GELU(),
            nn.Dropout(0.30),
            nn.Linear(256, 64),
            nn.BatchNorm1d(64),
            nn.GELU(),
            nn.Dropout(0.20),
            nn.Linear(64, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def _load_mlp_weights(filename: str, input_dim: int, num_classes: int) -> nn.Module:
    model = HybridSE_MLP(input_dim=input_dim, num_classes=num_classes).to(DEVICE)
    weight_path = MODELS_DIR / filename
    try:
        state = torch.load(weight_path, map_location=DEVICE, weights_only=True)
    except TypeError:
        state = torch.load(weight_path, map_location=DEVICE)
    model.load_state_dict(state)
    model.eval()
    return model


print(f"[AI] Đang nạp hệ thống Hybrid MLP trên {DEVICE.upper()}...")
mlp_5class   = _load_mlp_weights("best_mlp_se_5class.pt", 1095, len(CLASS_NAMES))
mlp_4groups  = _load_mlp_weights("multilabel_4groups_mlp.pt", 1068, 4)
mlp_16levers = _load_mlp_weights("multilabel_16_levers_mlp.pt", 1068, 16)

tfidf_vec   = joblib.load(MODELS_DIR / "tfidf_vec.pkl")
scaler_27   = joblib.load(MODELS_DIR / "psych_scaler.pkl")
sbert_model = SentenceTransformer(CONFIG["sbert_model"], device=DEVICE)

# Nạp từ điển FastText rút gọn (~30MB) bằng joblib (không cần cài fasttext trên Windows)
ft_pkl_path = MODELS_DIR / "ft_vocab_300d.pkl"
ft_bin_path = MODELS_DIR / "cc.vi.300.bin"
ft_vocab_dict: Optional[Dict[str, np.ndarray]] = None
ft_model: Any = None

if ft_pkl_path.exists():
    ft_vocab_dict = joblib.load(ft_pkl_path)
elif ft_bin_path.exists():
    if importlib.util.find_spec("fasttext") is not None:
        ft_lib = importlib.import_module("fasttext")
        ft_model = ft_lib.load_model(str(ft_bin_path))
    else:
        raise RuntimeError(
            "Máy Windows chưa cài thư viện 'fasttext' nên không đọc trực tiếp được 'cc.vi.300.bin'. "
            "Hãy tải tệp rút gọn 'ft_vocab_300d.pkl' (~30MB) từ Google Colab và đặt vào 'backend/models/'."
        )
else:
    raise FileNotFoundError(
        f"Không tìm thấy 'ft_vocab_300d.pkl' trong '{MODELS_DIR}'. "
        "Hãy tải tệp 'ft_vocab_300d.pkl' từ Google Colab đặt vào thư mục này."
    )

# Nạp bộ mô hình so sánh (TF-IDF, SBERT đơn, FastText đơn, KNN, K-Means)
COMPARE_MODEL_PATH = MODELS_DIR / "compare_models.pkl"
COMPARE_BUNDLE = joblib.load(COMPARE_MODEL_PATH) if COMPARE_MODEL_PATH.exists() else None
if COMPARE_BUNDLE is not None:
    print("[AI] Đã nạp compare_models.pkl (TF-IDF, SBERT, FastText, KNN, K-Means)!")
else:
    print("[AI] Chưa có compare_models.pkl — nút 'So sánh phương pháp' sẽ báo thiếu tệp.")

print("[AI] Đã nạp hoàn tất SBERT, FastText, Scaler và 3 nhánh MLP!")

# ==============================================================================
# 2. TỪ ĐIỂN TRI THỨC MIỀN & TRÍCH XUẤT ĐẶC TRƯNG HỢP NHẤT 1095 CHIỀU
# ==============================================================================
def _wb(pattern: str) -> str:
    """Bọc biên từ an toàn cho tiếng Việt có dấu và ký hiệu tiền tệ."""
    return rf"(?<!\w)(?:{pattern})(?!\w)"


LEXICON_16 = [
    _wb(r"khóa tài khoản|đình chỉ|phong tỏa|truy tố|khởi kiện|phạt|cảnh sát|công an|tòa án|mất tiền|bị hack|xâm nhập"),
    _wb(r"trúng thưởng|nhận quà|miễn phí|hoàn tiền|lãi suất|lợi nhuận|hoa hồng|tặng|voucher|triệu đồng|usd|\$"),
    _wb(r"ngân hàng|vietcombank|bidv|techcombank|mb|agribank|cục thuế|bộ công an|chính phủ|giám đốc|admin|cskh"),
    _wb(r"số lượng có hạn|chỉ còn|duy nhất|suất cuối|hết hạn|cuối cùng"),
    _wb(r"hàng nghìn người|nhiều khách hàng|đã nhận|cộng đồng|ai cũng"),
    _wb(r"khẩn cấp|ngay lập tức|trong vòng 24h|trong 2 giờ|gấp|ngay bây giờ|hôm nay|sắp hết hạn"),
    _wb(r"bật mí|bí mật|xem ngay ai|bạn có biết|kiểm tra ngay ai"),
    _wb(r"cứu giúp|hoàn cảnh|khó khăn|bệnh hiểm nghèo|quyên góp|ủng hộ|từ thiện"),
    _wb(r"tri ân|đền đáp|cảm ơn quý khách|quà tri ân|ưu đãi dành riêng"),
    _wb(r"đã đăng ký|theo thỏa thuận|cam kết|nghĩa vụ|bắt buộc xác nhận"),
    _wb(r"đối tác|bảo mật tuyệt đối|uy tín|đảm bảo 100%|chứng nhận"),
    _wb(r"giữ bí mật|không chia sẻ|tuyệt mật|chỉ mình bạn|đừng nói với ai"),
    _wb(r"kính gửi quý khách|chào bạn|tài khoản của bạn|số điện thoại của bạn|mã khách hàng"),
    _wb(r"mất quyền lợi|hủy gói|thu hồi|bị xóa|mất vĩnh viễn|ngừng cung cấp"),
    _wb(r"mã hồ sơ|số quyết định|thông báo số|công văn|biên lai|mã giao dịch"),
    _wb(r"anh yêu|em yêu|tình cảm|kết bạn|làm quen|nhớ em|nhớ anh|tri kỷ"),
]

PAT_CTA_VERBS      = _wb(r"nhấp vào|truy cập|bấm vào|click|xác minh|đăng nhập|cập nhật|tải về|gửi lại")
PAT_SENSITIVE_INFO = _wb(r"otp|mật khẩu|password|pin|cccd|cmnd|số thẻ|cvv|số tài khoản|chuyển khoản")
PAT_OUT_OF_BAND    = _wb(r"zalo|telegram|whatsapp|viber|messenger|liên hệ qua số")
PAT_TECH_ARTIFACTS = r"https?://\S+|www\.\S+|\b0\d{9,10}\b|\b\d{9,16}\b"
PAT_IMPERSONATION  = _wb(r"vietcombank|bidv|techcombank|mb|acb|tpbank|momo|zalopay|vnpost|giao hàng|công an|thuế|evn")

EXTRA_EVIDENCE_PATTERNS: List[Tuple[str, str]] = [
    ("Hành động thúc ép", PAT_CTA_VERBS),
    ("Yêu cầu thông tin nhạy cảm", PAT_SENSITIVE_INFO),
    ("Điều hướng kênh ngoài", PAT_OUT_OF_BAND),
    ("Liên kết / SĐT đáng ngờ", PAT_TECH_ARTIFACTS),
    ("Mạo danh cơ quan / Ngân hàng", PAT_IMPERSONATION),
]

VALID_VOWELS = set("aeiouyăâêôơưáàảãạắằẳẵặấầẩẫậéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")
ZERO_VEC_300 = np.zeros(300, dtype=np.float32)


def extract_27_realtime(text: str) -> np.ndarray:
    s = str(text)
    s_low = s.lower()
    feats = np.zeros(27, dtype=np.float32)

    for i, pat in enumerate(LEXICON_16):
        feats[i] = float(len(re.findall(pat, s_low)))

    feats[16] = float(len(re.findall(PAT_CTA_VERBS, s_low)))
    feats[17] = float(s.count("!") + s.count("?")) / max(len(s.split()), 1)
    feats[18] = float(len(re.findall(PAT_SENSITIVE_INFO, s_low)))
    feats[19] = float(len(re.findall(PAT_OUT_OF_BAND, s_low)))
    feats[20] = float(sum(1 for c in s if c.isupper())) / max(len(s), 1)

    feats[21] = float(len(re.findall(r"\d+", s))) / max(len(s.split()), 1)
    feats[22] = float(len(re.findall(r"\b[a-zA-Z0-9][\.\-\_\*][a-zA-Z0-9]\b", s)))
    feats[23] = float(len(re.findall(PAT_TECH_ARTIFACTS, s_low)))
    feats[24] = float(len(s)) / 500.0

    feats[25] = 1.0 if (feats[0:16].sum() > 0 and feats[23] > 0) else 0.0
    feats[26] = float(len(re.findall(PAT_IMPERSONATION, s_low)))

    return feats


def extract_fused_1095_batch(texts: List[str]) -> np.ndarray:
    cleaned = []
    for t in texts:
        s = re.sub(r"\b([a-zA-Z0-9])[\.\-\_\*](?=[a-zA-Z0-9]\b)", r"\1", str(t))
        words = s.split()
        if len(words) > 300:
            s = " ".join(words[:300])
        cleaned.append(word_tokenize(s, format="text"))

    sbert_emb = sbert_model.encode(cleaned, batch_size=64, show_progress_bar=False)
    sbert_n = normalize(sbert_emb, norm="l2")

    tfidf_mat = tfidf_vec.transform(cleaned)
    vocab = tfidf_vec.get_feature_names_out()
    ft_emb = np.zeros((len(cleaned), 300), dtype=np.float32)

    for i in range(len(cleaned)):
        row = tfidf_mat[i]
        w_sum = 0.0
        for col_idx, weight in zip(row.indices, row.data):
            word = vocab[col_idx]
            if ft_vocab_dict is not None:
                raw_vec = ft_vocab_dict.get(word)
                vec = np.asarray(raw_vec, dtype=np.float32) if raw_vec is not None else ZERO_VEC_300
            else:
                vec = np.asarray(ft_model.get_word_vector(word), dtype=np.float32)
            ft_emb[i] += float(weight) * vec
            w_sum += float(weight)
        if w_sum > 0:
            ft_emb[i] /= w_sum
    ft_n = normalize(ft_emb, norm="l2")

    raw_27 = np.vstack([extract_27_realtime(t) for t in texts])
    psych_n = scaler_27.transform(raw_27)

    return np.hstack([sbert_n, ft_n, psych_n]).astype(np.float32)


# ==============================================================================
# 3. BỘ LỌC CÂU VÔ NGHĨA, TRÍCH XUẤT BẰNG CHỨNG XAI & HÀM QUÉT ĐA CHẾ ĐỘ
# ==============================================================================
def validate_meaningful_sentence(text: str) -> Tuple[bool, str]:
    if not text or not str(text).strip():
        return False, "Chuỗi rỗng"

    s = str(text).strip()
    s_clean = re.sub(r"https?://\S+|www\.\S+|\S+@\S+", " link ", s)
    compact = s_clean.replace(" ", "")

    letters = [c.lower() for c in compact if c.isalpha()]
    if len(letters) < 4 or (len(letters) / max(len(compact), 1)) < 0.35:
        return False, "Chuỗi toàn số hoặc ký tự đặc biệt (VD: 1,2,3,4,5,6)"

    letters_joined = "".join(letters)
    if re.search(r"(.)\1{3,}", letters_joined) or (len(set(letters_joined)) <= 2 and len(letters_joined) >= 5):
        return False, "Chuỗi lặp ký tự vô nghĩa (VD: aaaa)"

    tokens = re.findall(r"[a-zA-ZÀ-ỹ]+", s_clean.lower())
    if len(tokens) < 2:
        return False, "Câu quá ngắn (dưới 2 từ)"
    if (sum(len(w) for w in tokens) / len(tokens)) <= 1.5:
        return False, "Chuỗi ký tự đơn rời rạc (VD: a f b c e)"

    valid_syllables = [w for w in tokens if any(ch in VALID_VOWELS for ch in w)]
    if len(valid_syllables) / len(tokens) < 0.5:
        return False, "Từ ngữ sai cấu trúc âm tiết / gõ ngẫu nhiên"

    return True, "Hợp lệ"


def format_group_combination(group_probs: np.ndarray, threshold: float = 0.50) -> Dict[str, Any]:
    all_groups = sorted(
        [
            {
                "group_id": i + 1,
                "name": GROUP_NAMES[i + 1],
                "score": round(float(group_probs[i]), 4),
                "percent": round(float(group_probs[i]) * 100, 1),
                "active": bool(group_probs[i] >= threshold),
            }
            for i in range(4)
        ],
        key=lambda x: x["score"],
        reverse=True,
    )

    ranked_groups = [g for g in all_groups if g["active"]]
    active_ids = sorted(g["group_id"] for g in ranked_groups)

    if not ranked_groups:
        return {
            "active_subset": [],
            "subset_label": "∅ (Không dính yếu tố nào)",
            "detailed_label": "∅ (Không kích hoạt nhóm nào)",
            "balance_type": "Không kích hoạt",
            "ranked_groups": [],
            "all_groups": all_groups,
        }

    scores = [g["score"] for g in ranked_groups]
    if len(active_ids) == 1:
        balance_type = "Dính đơn nhóm"
    elif (max(scores) - min(scores)) <= 0.12:
        balance_type = "Dính đồng đều giữa các nhóm"
    else:
        balance_type = "Dính nhiều nhóm (bên nhiều bên ít)"

    detailed_label = " + ".join(f"{g['name']} ({g['percent']}%)" for g in ranked_groups)

    return {
        "active_subset": active_ids,
        "subset_label": "{" + ", ".join(map(str, active_ids)) + "}",
        "detailed_label": detailed_label,
        "balance_type": balance_type,
        "ranked_groups": ranked_groups,
        "all_groups": all_groups,
    }


def _merge_overlapping_spans(spans: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not spans:
        return []
    spans.sort(key=lambda x: (x["start"], -(x["end"] - x["start"])))
    merged = [spans[0]]
    for cur in spans[1:]:
        prev = merged[-1]
        if cur["start"] >= prev["end"]:
            merged.append(cur)
        elif cur["end"] > prev["end"] and prev["source"] == "AI_Semantic" and cur["source"] == "Lexicon":
            merged[-1] = cur
    return merged


def _is_covered_by_spans(start: int, end: int, spans: List[Dict[str, Any]]) -> bool:
    return any(sp["start"] <= start and end <= sp["end"] for sp in spans)


def extract_evidence_spans(
    text: str,
    risk_score: float,
    risk_threshold: float = RISK_THRESHOLD,
) -> List[Dict[str, Any]]:
    raw_spans: List[Dict[str, Any]] = []

    for idx, pat in enumerate(LEXICON_16):
        lever_name = LEVER_NAMES_16[idx]
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            raw_spans.append({
                "start": m.start(),
                "end": m.end(),
                "phrase": text[m.start():m.end()],
                "factor": f"Đòn bẩy: {lever_name}",
                "source": "Lexicon",
                "impact": 1.0,
            })

    for factor_label, pat in EXTRA_EVIDENCE_PATTERNS:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            raw_spans.append({
                "start": m.start(),
                "end": m.end(),
                "phrase": text[m.start():m.end()],
                "factor": factor_label,
                "source": "Lexicon",
                "impact": 1.0,
            })

    if risk_score >= risk_threshold:
        token_matches = [
            m for m in re.finditer(r"[0-9a-zA-ZÀ-ỹ]+(?:[._-][0-9a-zA-ZÀ-ỹ]+)*", text)
            if len(m.group(0)) >= 2 and not _is_covered_by_spans(m.start(), m.end(), raw_spans)
        ]
        if 1 <= len(token_matches) <= 45:
            masked_texts = [
                text[:m.start()] + " " + text[m.end():]
                for m in token_matches
            ]
            X_masked = extract_fused_1095_batch(masked_texts)
            with torch.no_grad():
                probs_masked = torch.softmax(
                    mlp_5class(torch.tensor(X_masked, dtype=torch.float32).to(DEVICE)),
                    dim=-1,
                ).cpu().numpy()
            masked_risks = 1.0 - probs_masked[:, NORMAL_IDX]

            for m, m_risk in zip(token_matches, masked_risks):
                drop = float(risk_score - m_risk)
                if drop >= 0.08:
                    raw_spans.append({
                        "start": m.start(),
                        "end": m.end(),
                        "phrase": text[m.start():m.end()],
                        "factor": f"Ngữ nghĩa thao túng (giảm {drop * 100:.1f}% rủi ro nếu bỏ từ này)",
                        "source": "AI_Semantic",
                        "impact": round(drop, 4),
                    })

    return _merge_overlapping_spans(raw_spans)


def scan_texts(
    inputs: Union[str, List[str]],
    mode: str = "single",
    risk_threshold: float = RISK_THRESHOLD,
    group_threshold: float = 0.50,
    lever_threshold: float = 0.45,
) -> List[Dict[str, Any]]:
    if isinstance(inputs, str):
        if mode == "document":
            sub_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", inputs.strip()) if s.strip()]
            items = sub_sents if sub_sents else [inputs]
        else:
            items = [inputs]
    else:
        items = list(inputs)

    results: List[Any] = [None] * len(items)
    valid_indices: List[int] = []
    valid_texts: List[str] = []

    for idx, txt in enumerate(items):
        is_valid, reason = validate_meaningful_sentence(txt)
        if not is_valid:
            results[idx] = {
                "text": txt,
                "label": "KhongXacDinh",
                "reason": reason,
                "risk_score": 0.0,
                "group_analysis": format_group_combination(np.zeros(4)),
                "active_levers": [],
                "evidence_spans": [],
            }
        else:
            valid_indices.append(idx)
            valid_texts.append(txt)

    if valid_texts:
        X_1095 = extract_fused_1095_batch(valid_texts)
        X_t = torch.tensor(X_1095, dtype=torch.float32).to(DEVICE)

        with torch.no_grad():
            probs_5 = torch.softmax(mlp_5class(X_t), dim=-1).cpu().numpy()
            risk_scores = 1.0 - probs_5[:, NORMAL_IDX]
            g4_probs = torch.sigmoid(mlp_4groups(X_t[:, :1068])).cpu().numpy()
            l16_probs = torch.sigmoid(mlp_16levers(X_t[:, :1068])).cpu().numpy()

        for row_i, orig_idx in enumerate(valid_indices):
            r_score = float(risk_scores[row_i])
            g_info = format_group_combination(g4_probs[row_i], threshold=group_threshold)
            active_levers = [
                {"lever": LEVER_NAMES_16[j], "score": round(float(l16_probs[row_i, j]), 4)}
                for j in range(16)
                if l16_probs[row_i, j] >= lever_threshold
            ]
            active_levers.sort(key=lambda x: x["score"], reverse=True)

            if r_score >= risk_threshold:
                label = "Social_Engineering"
                if g_info["active_subset"]:
                    reason = f"Tấn công tổ hợp {g_info['subset_label']} ({g_info['balance_type']})"
                else:
                    reason = "Không khớp từ khóa cố định (∅) nhưng ngữ nghĩa câu (SBERT) có dấu hiệu thao túng"
            else:
                label = "Normal"
                reason = "Văn bản an toàn"
                # Ẩn tổ hợp nhóm và đòn bẩy tâm lý khi câu đã kết luận An toàn
                g_info = format_group_combination(np.zeros(4), threshold=group_threshold)
                active_levers = []

            evidence_spans = (
                extract_evidence_spans(items[orig_idx], r_score, risk_threshold)
                if r_score >= risk_threshold
                else []
            )

            results[orig_idx] = {
                "text": items[orig_idx],
                "label": label,
                "reason": reason,
                "risk_score": round(r_score, 4),
                "group_analysis": g_info,
                "active_levers": active_levers,
                "evidence_spans": evidence_spans,
            }

    if isinstance(inputs, str) and mode == "document":
        valid_res = [r for r in results if r["label"] != "KhongXacDinh"]
        if not valid_res:
            return [{
                "document": inputs,
                "overall_label": "KhongXacDinh",
                "overall_risk_score": 0.0,
                "combined_subset": "∅",
                "combined_groups": [],
                "sentences": results,
            }]

        group_max_map: Dict[int, Dict[str, Any]] = {}
        for r in valid_res:
            for g in r["group_analysis"].get("ranked_groups", []):
                gid = g["group_id"]
                if gid not in group_max_map or g["score"] > group_max_map[gid]["score"]:
                    group_max_map[gid] = g

        combined_groups = sorted(group_max_map.values(), key=lambda x: x["score"], reverse=True)
        union_g = sorted(group_max_map.keys())
        max_r = max(r["risk_score"] for r in valid_res)

        return [{
            "document": inputs,
            "overall_label": "Social_Engineering" if max_r >= risk_threshold else "Normal",
            "overall_risk_score": round(max_r, 4),
            "combined_subset": "{" + ", ".join(map(str, union_g)) + "}" if union_g else "∅",
            "combined_groups": combined_groups,
            "sentences": results,
        }]

    return results



# ==============================================================================
# 4. SO SÁNH ĐA PHƯƠNG PHÁP (1 LẦN QUÉT — KHÔNG GHI VÀO SQL SERVER)
# ==============================================================================
def _extract_feature_parts(text: str) -> Dict[str, Any]:
    s = re.sub(r"\b([a-zA-Z0-9])[\.\-\_\*](?=[a-zA-Z0-9]\b)", r"\1", str(text))
    words = s.split()
    if len(words) > 300:
        s = " ".join(words[:300])
    cleaned = [word_tokenize(s, format="text")]

    sbert_n = normalize(
        sbert_model.encode(cleaned, batch_size=1, show_progress_bar=False),
        norm="l2",
    ).astype(np.float32)

    tfidf_mat = tfidf_vec.transform(cleaned)
    vocab = tfidf_vec.get_feature_names_out()
    ft_emb = np.zeros((1, 300), dtype=np.float32)
    row = tfidf_mat[0]
    w_sum = 0.0
    for col_idx, weight in zip(row.indices, row.data):
        word = vocab[col_idx]
        if ft_vocab_dict is not None:
            raw_vec = ft_vocab_dict.get(word)
            vec = np.asarray(raw_vec, dtype=np.float32) if raw_vec is not None else ZERO_VEC_300
        else:
            vec = np.asarray(ft_model.get_word_vector(word), dtype=np.float32)
        ft_emb[0] += float(weight) * vec
        w_sum += float(weight)
    if w_sum > 0:
        ft_emb[0] /= w_sum
    ft_n = normalize(ft_emb, norm="l2").astype(np.float32)

    raw_27 = np.vstack([extract_27_realtime(text)])
    psych_n = scaler_27.transform(raw_27).astype(np.float32)
    x_1095 = np.hstack([sbert_n, ft_n, psych_n]).astype(np.float32)
    x_1068_n = normalize(np.hstack([sbert_n, ft_n]), norm="l2").astype(np.float32)

    return {
        "tfidf_mat": tfidf_mat,
        "sbert_n": sbert_n,
        "ft_n": ft_n,
        "x_1068_n": x_1068_n,
        "x_1095": x_1095,
    }

def _align_feature_matrix(X: Any, expected_dim: Optional[int]) -> Any:
    """Căn chỉnh (cắt hoặc đệm 0) số chiều cột và đồng bộ float32 cho scikit-learn."""
    if X is None or expected_dim is None:
        return X

    if hasattr(X, "toarray") and not isinstance(X, np.ndarray):
        arr = X.toarray().astype(np.float32, copy=False)
    else:
        arr = np.asarray(X, dtype=np.float32)

    if arr.ndim == 1:
        arr = arr.reshape(1, -1)

    cur = arr.shape[1]
    if cur > expected_dim:
        return np.ascontiguousarray(arr[:, :expected_dim], dtype=np.float32)
    if cur < expected_dim:
        pad = np.zeros((arr.shape[0], expected_dim - cur), dtype=np.float32)
        return np.ascontiguousarray(np.hstack([arr, pad]), dtype=np.float32)
    return np.ascontiguousarray(arr, dtype=np.float32)


def _resolve_model(bundle: Dict[str, Any], *keys: str) -> Any:
    """Lấy estimator từ bundle theo danh sách khóa tương thích (hỗ trợ cả v1 lẫn v2 two-groups)."""
    models_sub = bundle.get("models") if isinstance(bundle.get("models"), dict) else {}
    for k in keys:
        if k in bundle and bundle[k] is not None:
            return bundle[k]
        if k in models_sub and models_sub[k] is not None:
            return models_sub[k]
    return None


def _predict_binary_risk(clf: Any, X: Any, fallback_text: str = "") -> float:
    """Dự đoán xác suất lớp Social_Engineering an toàn cho cả estimator có/không có predict_proba."""
    expected_dim = getattr(clf, "n_features_in_", None)
    X_aligned = _align_feature_matrix(X, expected_dim)

    if hasattr(clf, "predict_proba"):
        try:
            proba = np.asarray(clf.predict_proba(X_aligned))
            if proba.ndim == 2 and proba.shape[1] >= 2:
                return float(proba[0, 1])
            return float(proba.ravel()[0])
        except Exception:
            if fallback_text:
                proba = np.asarray(clf.predict_proba([fallback_text]))
                return float(proba[0, 1] if (proba.ndim == 2 and proba.shape[1] >= 2) else proba.ravel()[0])
            raise

    if hasattr(clf, "decision_function"):
        score = float(np.asarray(clf.decision_function(X_aligned)).ravel()[0])
        return float(1.0 / (1.0 + np.exp(-np.clip(score, -20.0, 20.0))))

    pred = float(np.asarray(clf.predict(X_aligned)).ravel()[0])
    return 1.0 if pred >= 0.5 else 0.0


def _build_dense_compare_matrix(bundle: Dict[str, Any], text: str, parts: Dict[str, Any]) -> Optional[np.ndarray]:
    """Tạo ma trận dense khớp với scaler_dense / dense_svd của bundle v2 nếu có."""
    blocks = []
    tfidf_char = bundle.get("tfidf_char")
    fasttext_svd = bundle.get("fasttext_svd")
    if tfidf_char is not None and hasattr(tfidf_char, "transform"):
        char_mat = tfidf_char.transform([text])
        if fasttext_svd is not None and hasattr(fasttext_svd, "transform"):
            blocks.append(np.asarray(fasttext_svd.transform(char_mat), dtype=np.float32))
        else:
            blocks.append(np.asarray(char_mat.toarray(), dtype=np.float32))

    if not blocks:
        for k in ("x_1068_n", "sbert_n", "ft_n"):
            arr = parts.get(k)
            if arr is not None:
                blocks.append(np.asarray(arr, dtype=np.float32).reshape(1, -1))
                break

    if not blocks:
        return None

    X_dense = np.hstack(blocks) if len(blocks) > 1 else blocks[0]
    dense_svd = bundle.get("dense_svd")
    if dense_svd is not None and hasattr(dense_svd, "transform"):
        X_dense = _align_feature_matrix(X_dense, getattr(dense_svd, "n_features_in_", None))
        X_dense = np.asarray(dense_svd.transform(X_dense), dtype=np.float32)

    scaler_dense = bundle.get("scaler_dense")
    if scaler_dense is not None and hasattr(scaler_dense, "transform"):
        X_dense = _align_feature_matrix(X_dense, getattr(scaler_dense, "n_features_in_", None))
        X_dense = np.asarray(scaler_dense.transform(X_dense), dtype=np.float32)

    return X_dense


def _predict_cnn_1d(bundle: Dict[str, Any], X_dense: Optional[np.ndarray]) -> Optional[float]:
    """Chạy nhánh 1D-CNN nếu bundle v2 có lưu state_dict."""
    cnn_info = bundle.get("cnn_1d")
    if not isinstance(cnn_info, dict) or X_dense is None:
        return None
    state_dict = cnn_info.get("state_dict")
    in_dim = cnn_info.get("in_dim")
    if not state_dict or not in_dim:
        return None

    import torch.nn as nn

    class _Text1DCNN(nn.Module):
        def __init__(self, dim: int):
            super().__init__()
            self.conv1 = nn.Conv1d(1, 64, kernel_size=5, padding=2)
            self.relu = nn.ReLU()
            self.pool = nn.AdaptiveMaxPool1d(1)
            self.fc = nn.Linear(64, 1)

        def forward(self, x):
            h = self.pool(self.relu(self.conv1(x.unsqueeze(1)))).squeeze(-1)
            return self.fc(h).squeeze(-1)

    X_in = _align_feature_matrix(X_dense, int(in_dim))
    model = _Text1DCNN(int(in_dim))
    model.load_state_dict(state_dict)
    model.eval()
    with torch.no_grad():
        logits = model(torch.tensor(X_in, dtype=torch.float32)).cpu().numpy().ravel()[0]
        return float(1.0 / (1.0 + np.exp(-np.clip(logits, -20.0, 20.0))))


def compare_methods(text: str, risk_threshold: float = RISK_THRESHOLD) -> Dict[str, Any]:
    if COMPARE_BUNDLE is None:
        raise FileNotFoundError(
            "Chưa tìm thấy 'backend/models/compare_models.pkl'. "
            "Hãy chạy script xuất trên Google Colab rồi đặt tệp vào thư mục backend/models/."
        )

    is_valid, reason = validate_meaningful_sentence(text)
    if not is_valid:
        return {"text": text, "is_valid": False, "reason": reason, "models": []}

    bundle = COMPARE_BUNDLE if isinstance(COMPARE_BUNDLE, dict) else {}
    base_th = float(bundle.get("threshold", 0.50))
    t_feat = time.perf_counter()
    parts = _extract_feature_parts(text)
    feat_ms = (time.perf_counter() - t_feat) * 1000.0

    def _pack(
        key: str,
        name: str,
        feature_info: str,
        risk: float,
        th: float,
        ms: float,
        note: str = "",
        group: str = "Nhóm 2: Classification",
    ) -> Dict[str, Any]:
        risk_val = float(risk)
        # Nâng ngưỡng tối thiểu lên > 0.55 để tránh trường hợp điểm trung tính 0.50 (sigmoid(0))
        # bị kết luận nhầm là Social_Engineering trên các câu an toàn
        eff_th = max(float(th), 0.55) if key != "kmeans" else float(th)
        lbl = "Social_Engineering" if risk_val > eff_th else "Normal"
        return {
            "key": key,
            "name": name,
            "group": group,
            "feature_info": feature_info,
            "label": lbl,
            "risk_score": round(risk_val, 4),
            "percent": round(risk_val * 100.0, 2),
            "threshold": round(eff_th, 2),
            "inference_ms": round(ms, 2),
            "note": note,
        }


        # 1. Hybrid MLP (nhánh chính) - dùng ĐÚNG hàm extract_fused_1095_batch như scan_texts()
    t0 = time.perf_counter()
    x_1095_main = extract_fused_1095_batch([text])
    with torch.no_grad():
        probs_5 = torch.softmax(
            mlp_5class(torch.tensor(x_1095_main, dtype=torch.float32).to(DEVICE)),
            dim=-1,
        ).cpu().numpy()
    risk_main = float(1.0 - probs_5[0, NORMAL_IDX])
    main_res = _pack(
        "hybrid_mlp",
        "Hybrid MLP (Chính)",
        "SBERT + FastText + 27d",
        risk_main,
        risk_threshold,
        (time.perf_counter() - t0) * 1000.0,
        note="Mô hình chính",
        group="Mô hình chính",
    )


    all_models: List[Dict[str, Any]] = [main_res]

    # Ma trận TF-IDF (ưu tiên vectorizer đóng gói trong bundle)
    tfidf_vec = bundle.get("vectorizer") or bundle.get("tfidf_vec")
    tfidf_mat = (
        tfidf_vec.transform([text])
        if (tfidf_vec is not None and hasattr(tfidf_vec, "transform"))
        else parts.get("tfidf_mat")
    )
    X_dense = _build_dense_compare_matrix(bundle, text, parts)

    # Nhóm 1 (đại diện baseline TF-IDF / SBERT / FastText nếu có)
    clf_tfidf = _resolve_model(bundle, "clf_tfidf", "tfidf", "tfidf_clf")
    if clf_tfidf is not None and tfidf_mat is not None:
        t0 = time.perf_counter()
        risk_tfidf = _predict_binary_risk(clf_tfidf, tfidf_mat, fallback_text=text)
        all_models.append(
            _pack(
                "tfidf",
                "TF-IDF",
                "Statistical Feature Extraction",
                risk_tfidf,
                base_th,
                (time.perf_counter() - t0) * 1000.0,
                group="Nhóm 1: Feature Extraction",
            )
        )

    clf_sbert = _resolve_model(bundle, "clf_sbert", "sbert")
    if clf_sbert is not None and parts.get("sbert_n") is not None:
        t0 = time.perf_counter()
        risk_sbert = _predict_binary_risk(clf_sbert, parts["sbert_n"], fallback_text=text)
        all_models.append(
            _pack(
                "sbert",
                "SBERT đơn",
                "Sentence Embedding (768d)",
                risk_sbert,
                base_th,
                (time.perf_counter() - t0) * 1000.0,
                group="Nhóm 1: Feature Extraction",
            )
        )

    clf_ft = _resolve_model(bundle, "clf_fasttext", "fasttext", "ft")
    if clf_ft is not None and parts.get("ft_n") is not None:
        t0 = time.perf_counter()
        risk_ft = _predict_binary_risk(clf_ft, parts["ft_n"], fallback_text=text)
        all_models.append(
            _pack(
                "fasttext",
                "FastText đơn",
                "Word Embedding (300d)",
                risk_ft,
                base_th,
                (time.perf_counter() - t0) * 1000.0,
                group="Nhóm 1: Feature Extraction",
            )
        )

    # Nhóm 2: KNN, LinearSVC, SVM, MLP, 1D-CNN
    clf_knn = _resolve_model(bundle, "clf_knn", "knn")
    if clf_knn is not None and tfidf_mat is not None:
        t0 = time.perf_counter()
        knn_in = tfidf_mat
        if getattr(clf_knn, "n_features_in_", None) == (X_dense.shape[1] if X_dense is not None else -1):
            knn_in = X_dense
        risk_knn = _predict_binary_risk(clf_knn, knn_in, fallback_text=text)
        all_models.append(
            _pack(
                "knn",
                "KNN",
                "Instance-based Learning (cosine, k=7)",
                risk_knn,
                base_th,
                (time.perf_counter() - t0) * 1000.0,
                group="Nhóm 2: Classification",
            )
        )

    clf_lsvc = _resolve_model(bundle, "linear_svc", "clf_linear_svc", "svc_linear")
    if clf_lsvc is not None and tfidf_mat is not None:
        t0 = time.perf_counter()
        risk_lsvc = _predict_binary_risk(clf_lsvc, tfidf_mat, fallback_text=text)
        all_models.append(
            _pack(
                "linear_svc",
                "LinearSVC",
                "Supervised Learning (TF-IDF)",
                risk_lsvc,
                base_th,
                (time.perf_counter() - t0) * 1000.0,
                group="Nhóm 2: Classification",
            )
        )

    clf_svm = _resolve_model(bundle, "svm_rbf", "svm", "clf_svm")
    if clf_svm is not None and X_dense is not None:
        t0 = time.perf_counter()
        risk_svm = _predict_binary_risk(clf_svm, X_dense, fallback_text=text)
        all_models.append(
            _pack(
                "svm_rbf",
                "SVM",
                "Supervised Learning (RBF)",
                risk_svm,
                base_th,
                (time.perf_counter() - t0) * 1000.0,
                group="Nhóm 2: Classification",
            )
        )

    clf_mlp = _resolve_model(bundle, "mlp", "clf_mlp")
    if clf_mlp is not None and X_dense is not None:
        t0 = time.perf_counter()
        risk_mlp = _predict_binary_risk(clf_mlp, X_dense, fallback_text=text)
        all_models.append(
            _pack(
                "mlp",
                "MLP",
                "Neural Network (Dense)",
                risk_mlp,
                base_th,
                (time.perf_counter() - t0) * 1000.0,
                group="Nhóm 2: Classification",
            )
        )

    t0 = time.perf_counter()
    risk_cnn = _predict_cnn_1d(bundle, X_dense)
    if risk_cnn is not None:
        all_models.append(
            _pack(
                "cnn_1d",
                "1D-CNN",
                "Deep Learning (Conv1d)",
                risk_cnn,
                base_th,
                (time.perf_counter() - t0) * 1000.0,
                group="Nhóm 2: Classification",
            )
        )

    # K-Means (tách riêng phân cụm không giám sát, ép float32 + contiguous)
    centers = bundle.get("kmeans_centers")
    km_est = _resolve_model(bundle, "kmeans", "clf_kmeans")
    if centers is not None and parts.get("x_1068_n") is not None:
        t0 = time.perf_counter()
        centers_arr = np.asarray(centers, dtype=np.float32)
        vec = np.asarray(
            _align_feature_matrix(parts["x_1068_n"], centers_arr.shape[1]),
            dtype=np.float32,
        )[0]
        se_idx = int(bundle.get("kmeans_se_cluster", 1))
        norm_idx = int(bundle.get("kmeans_norm_cluster", 0))
        d_se = float(np.linalg.norm(vec - centers_arr[se_idx]))
        d_norm = float(np.linalg.norm(vec - centers_arr[norm_idx]))
        risk_km = d_norm / (d_se + d_norm + 1e-8)
        all_models.append(
            _pack(
                "kmeans",
                "K-Means",
                f"{centers_arr.shape[1]}d (2 cụm)",
                risk_km,
                0.50,
                (time.perf_counter() - t0) * 1000.0,
                "Phân cụm không giám sát",
                "Phân cụm tham khảo",
            )
        )
    elif km_est is not None and X_dense is not None and hasattr(km_est, "predict"):
        t0 = time.perf_counter()
        km_expected = getattr(km_est, "n_features_in_", None)
        km_in = _align_feature_matrix(X_dense, km_expected)
        target_dtype = getattr(getattr(km_est, "cluster_centers_", None), "dtype", np.float32)
        km_in = np.ascontiguousarray(km_in, dtype=target_dtype)
        cid = int(np.asarray(km_est.predict(km_in)).ravel()[0])
        cluster_map = bundle.get("kmeans_cluster_map") or {}
        risk_km = float(cluster_map.get(cid, cid))
        all_models.append(
            _pack(
                "kmeans",
                "K-Means",
                "2 cụm (Unsupervised)",
                risk_km,
                0.50,
                (time.perf_counter() - t0) * 1000.0,
                "Phân cụm không giám sát",
                "Phân cụm tham khảo",
            )
        )

    main_label = main_res["label"]
    for m in all_models:
        m["matches_main"] = (m["label"] == main_label)
        m["diff_percent"] = round(m["percent"] - main_res["percent"], 2)

    # Thống kê đồng thuận chỉ tính các mô hình phân loại có giám sát (loại trừ K-Means)
    supervised_models = [m for m in all_models if m["key"] != "kmeans"]
    se_count = sum(1 for m in supervised_models if m["label"] == "Social_Engineering")
    agree_count = sum(1 for m in supervised_models if m["matches_main"])
    total_supervised = len(supervised_models)

    return {
        "text": text,
        "is_valid": True,
        "feature_extract_ms": round(feat_ms, 2),
        "main_label": main_label,
        "main_percent": main_res["percent"],
        "se_count": se_count,
        "normal_count": total_supervised - se_count,
        "agree_count": agree_count,
        "total_models": total_supervised,
        "agreement_percent": round(agree_count / max(total_supervised, 1) * 100.0, 1),
        "feature_groups": bundle.get("feature_groups", []),
        "classifiers_meta": bundle.get("classifiers_meta", []),
        "models": all_models,
    }
