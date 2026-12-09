# Forensic briefing

[Open the nine-slide PDF](briefing.pdf) · [Edit the slide text, vector timeline and tables](slides.py)

The briefing follows a returned lane grant, a register dependency, an early store lookup and an integrated cache-feedback event into measured timing. It then considers predictor reset sensitivity, the archive's workload selection and the limits of inference about the competition. The interactive links at the foot of each slide point to the associated evidence on the assigned branch. [Controlled upstream factorial](../crosscheck/README.md) · [Project impact matrix](../experiments/impact.md) · [Official operating assumptions](../upstream/README.md)

From the repository root on Debian or Ubuntu with Python 3, ReportLab, DejaVu fonts and Poppler installed, regenerate the editable vector PDF and optionally rasterize the pages for inspection.

```sh
python3 forensic/presentation/slides.py
pdfinfo -url forensic/presentation/briefing.pdf
out=$(mktemp -d)
pdftoppm -r 96 -png forensic/presentation/briefing.pdf "$out/page"
```

All nine rendered pages were visually inspected. The final export has 960 × 540 point pages and 25 linked evidence references. The script checks that every evidence path exists in the checkout before writing the PDF.
