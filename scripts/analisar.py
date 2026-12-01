"""Resume rodadas em CSV e produz gráficos sem misturar fallback com GPU real."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median, quantiles

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MaxNLocator

CORES = {"SerialCPU": "#34496A", "ParallelCPU": "#197D75", "ParallelGPU": "#B45624"}
TITULOS = {
    "PG2701-MobyDick.txt": "Moby Dick",
    "PG345-Dracula.txt": "Drácula",
    "PG996-DonQuixote.txt": "Dom Quixote",
    "MobyDick-217452.txt": "Moby Dick",
    "Dracula-165307.txt": "Drácula",
    "DonQuixote-388208.txt": "Dom Quixote",
}


def resumir(medicoes):
    grupos = defaultdict(dict)
    metadados = {}
    with medicoes.open(encoding="utf-8", newline="") as entrada:
        for linha in csv.DictReader(entrada):
            arquivo, palavra, metodo, status = (linha[c] for c in ("arquivo", "palavra", "metodo", "status"))
            threads = int(linha["threads_cpu"] or 0)
            chave = (arquivo, palavra, metodo, threads, status)
            rodada = int(linha["rodada"])
            milissegundos = int(linha["tempo_ns"]) / 1_000_000
            if rodada in grupos[chave] or rodada < 1 or milissegundos < 0:
                raise ValueError(f"Rodada repetida ou valor inválido: {linha}")
            grupos[chave][rodada] = milissegundos
            id_texto = (arquivo, palavra)
            dados = (int(linha["tokens"]), int(linha["ocorrencias"]))
            if metadados.setdefault(id_texto, dados) != dados:
                raise ValueError(f"Contagens divergentes para {id_texto}")

    if not grupos:
        raise ValueError("O CSV está vazio.")
    tempos = {}
    for chave, rodadas in grupos.items():
        if len(rodadas) < 3 or sorted(rodadas) != list(range(1, len(rodadas) + 1)):
            raise ValueError(f"Série incompleta: {chave}")
        tempos[chave] = median(rodadas.values())

    linhas = []
    for chave, rodadas in sorted(grupos.items()):
        arquivo, palavra, metodo, threads, status = chave
        tokens, ocorrencias = metadados[arquivo, palavra]
        valores = list(rodadas.values())
        q1, _, q3 = quantiles(valores, method="inclusive")
        tempo = tempos[chave]
        base = tempos[arquivo, palavra, "SerialCPU", 1, "MEDIDO"]
        speedup = base / tempo if status == "MEDIDO" and tempo > 0 else None
        eficiencia = speedup / threads if speedup is not None and metodo == "ParallelCPU" else None
        linhas.append(dict(arquivo=arquivo, palavra=palavra, tokens=tokens, metodo=metodo,
                          threads_cpu=threads or "", status=status, ocorrencias=ocorrencias, n=len(valores),
                          mediana_ms=tempo, q1_ms=q1, q3_ms=q3, media_ms=sum(valores) / len(valores),
                          minimo_ms=min(valores), maximo_ms=max(valores), speedup=speedup,
                          eficiencia_cpu=eficiencia))
    return linhas


def formatar(numero, _):
    return f"{numero:g}".replace(".", ",")


def graficos(linhas, destino):
    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False,
                         "axes.spines.right": False, "axes.titleweight": "bold", "font.size": 10})
    arquivos = sorted({(l["arquivo"], l["palavra"]) for l in linhas})
    altura = max(3.8, 2.7 * ((len(arquivos) + 2) // 3))
    colunas = min(3, len(arquivos))
    fig, eixos = plt.subplots((len(arquivos) + 2) // 3, colunas, figsize=(4.1 * colunas, altura),
                               squeeze=False, layout="constrained")
    fig.suptitle("Tempo de contagem por configuração", x=.012, ha="left", fontsize=17, fontweight="bold")
    for eixo, (arquivo, palavra) in zip(eixos.flat, arquivos):
        grupo = [l for l in linhas if (l["arquivo"], l["palavra"]) == (arquivo, palavra) and l["status"] == "MEDIDO"]
        grupo.sort(key=lambda l: (list(CORES).index(l["metodo"]), l["threads_cpu"] or 0))
        rotulos = [f'{l["threads_cpu"]} t' if l["metodo"] == "ParallelCPU" else
                   "Serial" if l["metodo"] == "SerialCPU" else "GPU" for l in grupo]
        medianas = [l["mediana_ms"] for l in grupo]
        erros = [[l["mediana_ms"] - l["q1_ms"] for l in grupo], [l["q3_ms"] - l["mediana_ms"] for l in grupo]]
        eixo.bar(rotulos, medianas, color=[CORES[l["metodo"]] for l in grupo],
                 yerr=erros, capsize=3, error_kw={"elinewidth": 1, "ecolor": "#263444"})
        eixo.set_title(TITULOS.get(arquivo, arquivo))
        eixo.set_ylabel("Mediana (ms)")
        eixo.yaxis.set_major_formatter(FuncFormatter(formatar))
        eixo.grid(axis="y", alpha=.22)
        eixo.set_axisbelow(True)
    for eixo in list(eixos.flat)[len(arquivos):]:
        eixo.set_visible(False)
    fig.savefig(destino / "tempos.png", dpi=180)
    plt.close(fig)

    fig, eixo = plt.subplots(figsize=(8.1, 4.1), layout="constrained")
    eixo.set_title("Ganho de velocidade da CPU paralela", loc="left", fontsize=16, pad=13)
    for indice, (arquivo, palavra) in enumerate(arquivos):
        grupo = sorted((l for l in linhas if l["metodo"] == "ParallelCPU" and l["speedup"] is not None
                        and (l["arquivo"], l["palavra"]) == (arquivo, palavra)), key=lambda l: l["threads_cpu"])
        if grupo:
            eixo.plot([l["threads_cpu"] for l in grupo], [l["speedup"] for l in grupo],
                      marker=["o", "s", "^"][indice % 3], linewidth=2, label=TITULOS.get(arquivo, arquivo))
    eixo.axhline(1, color="#596779", linestyle="--", linewidth=1, label="SerialCPU (referência)")
    eixo.set(xlabel="Threads no pool", ylabel="Speedup (vezes)", ylim=(0, None))
    eixo.xaxis.set_major_locator(MaxNLocator(integer=True))
    eixo.yaxis.set_major_formatter(FuncFormatter(formatar))
    eixo.grid(alpha=.22)
    eixo.legend(frameon=False, loc="upper left")
    fig.savefig(destino / "speedup_cpu.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("medicoes", type=Path)
    parser.add_argument("graficos", type=Path)
    args = parser.parse_args()
    linhas = resumir(args.medicoes)
    resumo = args.medicoes.with_name("resumo.csv")
    with resumo.open("w", encoding="utf-8", newline="") as saida:
        escritor = csv.DictWriter(saida, fieldnames=list(linhas[0]))
        escritor.writeheader()
        for linha in linhas:
            escritor.writerow({c: f"{v:.6f}" if isinstance(v, float) else v for c, v in linha.items()})
    args.graficos.mkdir(parents=True, exist_ok=True)
    graficos(linhas, args.graficos)


if __name__ == "__main__":
    main()
