import logging
import re
import subprocess
from collections import Counter
from typing import List

from pypdf import PdfReader

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class PdfFilter:
    def __init__(
        self,
        languages_to_keep=None,
        apply_form_check=True,
        apply_download_spam_check=True,
        download_spam_threshold=0.004,
    ):
        super().__init__()
        self.languages_to_keep = None
        self.apply_form_check = apply_form_check
        self.apply_download_spam_check = apply_download_spam_check
        self.download_spam_threshold = download_spam_threshold

    def _is_form(self, pdf_reader) -> bool:
        # Check if the PDF is a form
        if pdf_reader.get_form_text_fields():
            return True
        return False  # Not a form

    def _is_download_spam(self, base_text: str) -> bool:
        seo_words = {
            "download",
            "pdf",
            "epub",
            "mobi",
            "free",
            "ebook",
            "file",
            "save",
            "casino",
            "viagra",
            "cialis",
            "ciprofloxacin",
        }

        base_text = base_text.strip().lower()
        clean_text = re.sub(r"\W+", " ", base_text)

        word_counts = Counter(clean_text.split())
        total_words = len(clean_text.split())

        if total_words == 0:
            return False

        seo_score = sum(word_counts[word] for word in seo_words if word in word_counts)

        return (seo_score / total_words) > self.download_spam_threshold
    
    def filter_out_pdf(self, local_pdf_path: str) -> bool:
        return False
    

if __name__ == "__main__":
    import tempfile
    from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait

    import boto3
    from tqdm import tqdm

    from olmocr.s3_utils import parse_s3_path

    # Quiet logs from pypdf
    logging.getLogger("pypdf").setLevel(logging.ERROR)

    def process_pdf(s3_path):
        """
        Process a single PDF file to determine if it should be kept or removed.
        """
        s3_bucket, s3_key = parse_s3_path(s3_path)
        pdf_s3 = boto3.client("s3")

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=True) as tmp_file:
            pdf_s3.download_fileobj(s3_bucket, s3_key, tmp_file)
            tmp_file.flush()

            # Perform filtering logic
            if filter.filter_out_pdf(tmp_file.name):
                return s3_path, "remove"
            else:
                return s3_path, "keep"

    # Load the list of S3 paths with a progress bar
    with open("/home/ubuntu/s2pdf_paths_1M.txt", "r") as f:
        s3_work_paths: List[str] = list(filter(None, (line.strip() for line in tqdm(f, desc="Loading paths"))))

    # Initialize the PDF filter
    filter = PdfFilter(
        languages_to_keep=None,  # none means could not detect language, that's okay keep it, might be an OCR
        apply_download_spam_check=True,
        apply_form_check=True,
    )

    # Output files
    keep_path = "/home/ubuntu/s2pdf_paths_filter_keep.txt"
    remove_path = "/home/ubuntu/s2pdf_paths_filter_remove.txt"

    max_pending = 20  # Limit on the number of concurrent futures
    total_pdfs = len(s3_work_paths)
    pdf_iter = iter(s3_work_paths)  # Iterator for PDFs

    # Process the PDFs with limited concurrent futures
    with open(keep_path, "w") as fkeep, open(remove_path, "w") as fremove:
        with ProcessPoolExecutor(max_workers=max_pending) as executor:
            pending_futures = {}

            with tqdm(total=total_pdfs, desc="Processing PDFs") as pbar:
                # Submit initial batch of futures
                for _ in range(min(max_pending, total_pdfs)):
                    s3_path = next(pdf_iter)
                    future = executor.submit(process_pdf, s3_path)
                    pending_futures[future] = s3_path

                while pending_futures:
                    # Wait for the next future to complete
                    done, _ = wait(  # type: ignore
                        pending_futures.keys(),
                        timeout=0.1,
                        return_when=FIRST_COMPLETED,
                    )

                    for future in done:
                        s3_path = pending_futures.pop(future)
                        try:
                            s3_path, result = future.result()
                            if result == "keep":
                                fkeep.write(s3_path + "\n")
                            elif result == "remove":
                                fremove.write(s3_path + "\n")
                        except Exception as e:
                            print(f"Error processing {s3_path}: {e}")

                        # Update the progress bar
                        pbar.update(1)

                        # Submit a new future if there are more PDFs
                        try:
                            s3_path = next(pdf_iter)
                            future = executor.submit(process_pdf, s3_path)
                            pending_futures[future] = s3_path
                        except StopIteration:
                            pass  # No more PDFs to process
