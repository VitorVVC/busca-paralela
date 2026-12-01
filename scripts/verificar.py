"""Verifica a contagem em casos-limite e audita um CSV de resultados, se informado."""
import argparse
import csv
import re
import subprocess
import unicodedata
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory


def conferir(condicao, mensagem):
    if not condicao:
        raise SystemExit(mensagem)


def contar_independente(texto, palavra):
    normalizado = unicodedata.normalize("NFC", texto.lower())
    tokens = []
    token = []
    for caractere in normalizado:
        categoria = unicodedata.category(caractere)[0]
        if categoria in "LN" or categoria == "M" and token:
            token.append(caractere)
        elif token:
            tokens.append("".join(token))
            token.clear()
    if token:
        tokens.append("".join(token))
    return len(tokens), tokens.count(unicodedata.normalize("NFC", palavra.strip().lower()))


def auditar(csv_path, dados):
    grupos = defaultdict(list)
    with csv_path.open(encoding="utf-8", newline="") as entrada:
        for linha in csv.DictReader(entrada):
            grupos[linha["arquivo"], linha["palavra"]].append(linha)
    conferir(bool(grupos), f"CSV vazio: {csv_path}")
    ambiente = csv_path.with_name("ambiente.txt").read_text(encoding="utf-8")
    repeticoes = int(re.search(r"^Repetições: (\d+);", ambiente, re.M).group(1))
    escalas = re.search(r"^Threads avaliadas: \[(.*)\]$", ambiente, re.M).group(1).split(", ")
    total = 0
    for (arquivo, palavra), linhas in grupos.items():
        caminho = dados / arquivo
        tokens, ocorrencias = contar_independente(caminho.read_text(encoding="utf-8"), palavra)
        resumo = defaultdict(set)
        for linha in linhas:
            metodo = linha["metodo"]
            threads = linha["threads_cpu"]
            status = linha["status"]
            conferir(int(linha["tokens"]) == tokens and int(linha["ocorrencias"]) == ocorrencias,
                     f"Contagem divergente para {arquivo} em {metodo}.")
            conferir(int(linha["tempo_ns"]) >= 0, f"Tempo inválido: {linha}")
            rodada = int(linha["rodada"])
            chave = (metodo, threads, status)
            conferir(rodada not in resumo[chave], f"Rodada duplicada: {linha}")
            resumo[chave].add(rodada)
        obrigatorios = {("SerialCPU", "1", "MEDIDO")}
        obrigatorios.update(("ParallelCPU", t, "MEDIDO") for t in escalas)
        opcionais = {("ParallelGPU", "", "MEDIDO"), ("GPU_FallbackCPU", "1", "DEMONSTRATIVO")}
        conferir(obrigatorios <= resumo.keys() and len(resumo.keys() - obrigatorios) <= 1
                 and resumo.keys() - obrigatorios <= opcionais,
                 f"Configurações inválidas: {arquivo}")
        conferir(all(r == set(range(1, repeticoes + 1)) for r in resumo.values()),
                 f"Repetições incompletas: {arquivo}")
        digest = sha256(caminho.read_bytes()).hexdigest()
        conferir(f"{arquivo} | bytes={caminho.stat().st_size} | tokens={tokens} | sha256={digest}" in ambiente,
                 f"Metadados e hash divergentes: {arquivo}")
        total += len(linhas)
    print(f"{csv_path}: {total} rodadas verificadas em {len(grupos)} entradas.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jar", type=Path)
    parser.add_argument("--modo", choices=["cpu", "auto", "gpu"], default="cpu")
    parser.add_argument("--resultados", type=Path)
    parser.add_argument("--dados", type=Path, default=Path("dados"))
    parser.add_argument("--java", default="java")
    args = parser.parse_args()
    with TemporaryDirectory() as pasta:
        raiz = Path(pasta)
        texto = raiz / "limites.txt"
        vazio = raiz / "vazio.txt"
        texto.write_text(("outro " * 31) + "CAFÉ, cafe\u0301! cafés; café-café; cafe; 7", encoding="utf-8")
        vazio.write_text("", encoding="utf-8")
        for palavra in ("café", "ausente"):
            saida = raiz / palavra
            subprocess.run([args.java, "-jar", str(args.jar), args.modo, str(saida), palavra,
                            "3", "1", "1,2,8", str(texto), str(vazio)],
                           check=True, stdout=subprocess.DEVNULL)
            auditar(saida / "medicoes.csv", raiz)
    if args.resultados:
        auditar(args.resultados, args.dados)


if __name__ == "__main__":
    main()
