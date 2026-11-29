Convert the provided experiment CSV/data artifact into a clean, publication-ready LaTeX `booktabs` table (`table.tex`).

Rules:
- Wrap in `\begin{table}[t]` ... `\end{table}` with `\centering`, `\caption{...}`, `\label{tab:...}`, and `\begin{tabular}{...}` ... `\end{tabular}`.
- Use `\toprule`, `\midrule`, and `\bottomrule` (from `booktabs`).
- Bold the best numeric score per metric column using `\textbf{...}`.
- Output ONLY `<file path="table.tex">...</file>`.
