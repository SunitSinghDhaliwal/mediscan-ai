import torch  
from transformers import AutoModel, AutoTokenizer  
import os  

# 1. Set visible GPUs (optional, for multi-GPU)  
# os.environ["CUDA_VISIBLE_DEVICES"] = "0"  

model_path = "./"   

# 2. Detect the best dtype for your hardware  
if torch.cuda.is_available():  
    cap = torch.cuda.get_device_capability(0)  
    if cap[0] >= 8:  
        dtype = torch.bfloat16  
    elif cap[0] >= 7:  
        dtype = torch.float16  
    else:  
        dtype = torch.float32  
    print(f"Using dtype: {dtype} on {torch.cuda.get_device_name(0)}")  
else:  
    dtype = torch.float32  
    print("CUDA not available, falling back to CPU.")  

# 3. Load model with device_map  
tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)  
model = AutoModel.from_pretrained(  
    model_path,  
    trust_remote_code=True,  
    use_safetensors=True,  
    dtype=dtype,  
    device_map="cuda" if torch.cuda.is_available() else "cpu"  
).eval()  

# 4. Image path  
image_file = r'images.jpeg'  

# 5. Create output directory  
output_dir = './output_results/images'  
os.makedirs(output_dir, exist_ok=True)  

prompt = "<image>Document parsing"


print("\n" + "="*50)
print("STARTING INFERENCE...")
print("="*50)

# 6. Run inference directly without suppressing stdout
# Reduced max_length to 2048 to prevent infinite generation loops on JSON output
model.infer(  
    tokenizer,  
    prompt=prompt,  
    image_file=image_file,  
    output_path=output_dir,  
    base_size=1024,  
    image_size=1024,  
    crop_mode=False,  
    max_length=2048,  
    no_repeat_ngram_size=0,  # Disabled or lowered to avoid breaking JSON structure
    ngram_window=128,  
    save_results=True,  
)  

output_file_path = os.path.join(output_dir, "test.md")
print(f"\n[SUCCESS] Execution finished. Check output folder: {output_dir}")
# import re
# from html import unescape


# # Known checkbox-option sets for common intake-form fields where the label
# # itself is implied by context rather than printed before the checkboxes.
# # Add more (option_signature -> label) as you see new templates.
# KNOWN_CHECKBOX_FIELDS = {
#     frozenset({"male", "female", "other"}): "Gender",
#     frozenset({"he/him", "she/her", "they/them", "other"}): "Pronouns",
#     frozenset({"self", "spouse", "parent", "other"}): "Relationship to Patient",
#     frozenset({"phone", "email", "text"}): "Preferred Contact Method",
#     frozenset({"yes", "no", "former smoker"}): "Smoke/tobacco use",
#     frozenset({"yes", "no", "occasionally"}): "Consume alcohol",
# }


# def _guess_label_from_options(cell):
#     """Match the full set of checkbox options in a cell against known
#     field signatures, so rows with no adjacent label still get a real key."""
#     options = re.findall(r'[☒□]\s*([^☒□]+?)(?=\s*[☒□]|$)', cell)
#     options = {o.strip().lower().rstrip('?') for o in options if o.strip()}
#     if not options:
#         return None
#     return KNOWN_CHECKBOX_FIELDS.get(frozenset(options))


# def parse_ocr_table(text):
#     m = re.search(r'<table>.*?</table>', text, re.DOTALL)
#     if not m:
#         return {}
#     table_html = m.group(0)

#     rows = re.findall(r'<tr>(.*?)</tr>', table_html, re.DOTALL)

#     result = {}

#     def add_unique(key, value):
#         """Never silently overwrite — dedupe keys instead of colliding."""
#         if key not in result:
#             result[key] = value
#             return
#         i = 2
#         while f"{key} ({i})" in result:
#             i += 1
#         result[f"{key} ({i})"] = value

#     for row in rows:
#         cells = re.findall(r'<td.*?>(.*?)</td>', row, re.DOTALL)
#         cells = [unescape(c).strip() for c in cells]

#         if not any(cells):
#             continue

#         for cell in cells:
#             if not cell:
#                 continue

#             # Case A: "Label? □Yes ☒No ..." — question + checkboxes in ONE cell.
#             # Detect this BEFORE the plain kv match, since these cells often
#             # contain a "?" but no ":" (or a ":" inside the label itself).
#             box_match = re.search(r'[☒□]', cell)
#             if box_match:
#                 # split off the label text preceding the first checkbox symbol
#                 label = cell[:box_match.start()].strip()
#                 label = label.rstrip('?:').strip()
#                 checked = re.findall(r'☒\s*([^☒□]+?)(?=\s*[☒□]|$)', cell)
#                 checked = [c.strip() for c in checked if c.strip()]

#                 if label:
#                     # inline question+checkbox, e.g. "Do you have allergies? □Yes ☒No"
#                     add_unique(label, checked if checked else None)
#                 else:
#                     # No label text in this cell. Try matching the option set
#                     # against known field signatures first (e.g. Male/Female/
#                     # Other -> "Gender"), then fall back to the previous cell
#                     # in the row, then finally to a generic bucket.
#                     known_label = _guess_label_from_options(cell)
#                     if known_label:
#                         add_unique(known_label, checked if checked else None)
#                     else:
#                         idx = cells.index(cell)
#                         fallback_label = cells[idx - 1].rstrip('?:').strip() if idx > 0 else "selected"
#                         add_unique(fallback_label, checked if checked else None)
#                 continue

#             # Case B: "Key: Value" — normal field
#             kv = re.match(r'^([^:]{2,60}):\s*(.*)$', cell)
#             if kv:
#                 key, value = kv.group(1).strip(), kv.group(2).strip()
#                 # keep empty-value keys instead of dropping them
#                 add_unique(key, value if value else "")
#                 continue

#             # Case C: section header / standalone statement
#             if len(cells) == 1:
#                 add_unique(f"note_{len(result)}", cell)

#     return result


# # if __name__ == "__main__":
#     import sys, json
#     html_path = sys.argv[1] if len(sys.argv) > 1 else "./output_results/images/emr_form_0011_parsed.html"
#     with open(html_path, "r", encoding="utf-8") as f:
#         text = f.read()
#     data = parse_ocr_table(text)
#     print(json.dumps(data, indent=2, ensure_ascii=False))
