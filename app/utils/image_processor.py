import os
import shutil
from PIL import Image
import pytesseract


class ImageProcessor:
    def __init__(self):
        self.last_error = None
        self.tesseract_path = self._detect_tesseract_path()
        self.ocr_available = bool(self.tesseract_path)
        if self.tesseract_path:
            pytesseract.pytesseract.tesseract_cmd = self.tesseract_path
        else:
            print("警告：未找到Tesseract-OCR，可通过环境变量 TESSERACT_CMD 指定路径")

    @staticmethod
    def _detect_tesseract_path():
        """按环境变量 -> PATH -> Windows常见安装目录探测 Tesseract。"""
        env_cmd = os.getenv('TESSERACT_CMD', '').strip()
        if env_cmd and os.path.exists(env_cmd):
            return env_cmd

        in_path = shutil.which('tesseract')
        if in_path:
            return in_path

        for candidate in (
            r'C:\Program Files\Tesseract-OCR\tesseract.exe',
            r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
        ):
            if os.path.exists(candidate):
                return candidate
        return None
    
    def extract_text_from_image(self, image_path):
        """从图片中提取文本；失败或未安装 OCR 时返回空字符串并记录 last_error。"""
        self.last_error = None
        try:
            if not self.ocr_available:
                self.last_error = "Tesseract-OCR未安装，无法识别图片中的文本。"
                print(self.last_error)
                return ""
            
            image = Image.open(image_path)
            text = pytesseract.image_to_string(image, lang='chi_sim+eng')
            cleaned = text.strip()
            if not cleaned:
                self.last_error = "未能识别到文本内容"
                return ""
            print(f"OCR识别结果：{cleaned}")
            return cleaned
        except Exception as e:
            self.last_error = f"图片处理失败: {str(e)}"
            print(self.last_error)
            return ""
    
    def extract_triples_from_text(self, text):
        """从文本中提取三元组"""
        triples = []
        
        if not text:
            print("文本为空，无法提取三元组")
            return triples
        
        lines = text.split('\n')
        for line in lines:
            line = line.strip()
            if line and ('，' in line or ',' in line):
                sep = '，' if '，' in line else ','
                parts = line.split(sep)
                if len(parts) >= 3:
                    triples.append({
                        'head_entity': parts[0].strip(),
                        'relation': parts[1].strip(),
                        'tail_entity': sep.join(parts[2:]).strip()
                    })
        
        print(f"提取到的三元组数量：{len(triples)}")
        return triples
    
    def process_image(self, image_path):
        """处理图片，提取文本内容"""
        return self.extract_text_from_image(image_path)
