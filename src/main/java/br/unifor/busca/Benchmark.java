package br.unifor.busca;

import java.io.IOException;
import java.io.PrintWriter;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.Random;
import java.util.concurrent.Executors;
import java.util.concurrent.ThreadPoolExecutor;

public final class Benchmark {
    private record Metodo(String nome, int threads, String estado, Acao acao) {}
    private record Medicao(int ocorrencias, long nanos) {}

    @FunctionalInterface
    private interface Acao {
        int contar(Texto texto, int[] alvo) throws Exception;
    }

    private Benchmark() {}

    public static void main(String[] args) throws Exception {
        if (args.length == 1 && args[0].equals("--help")) {
            uso(System.out);
            return;
        }
        if (args.length < 7) {
            uso(System.err);
            System.exit(2);
        }
        String modo = args[0];
        if (!List.of("auto", "gpu", "cpu").contains(modo)) {
            throw new IllegalArgumentException("Modo esperado: auto, gpu ou cpu.");
        }
        Path saida = Path.of(args[1]);
        String palavra = args[2];
        int[] alvo = Texto.alvo(palavra);
        int repeticoes = Integer.parseInt(args[3]);
        int aquecimentos = Integer.parseInt(args[4]);
        int[] escalas = Arrays.stream(args[5].split(",", -1)).mapToInt(Integer::parseInt).distinct().sorted().toArray();
        if (repeticoes < 3 || aquecimentos < 0 || escalas[0] < 1 || escalas[escalas.length - 1] > 256) {
            throw new IllegalArgumentException("Use pelo menos 3 repetições, aquecimento >= 0 e 1 a 256 threads.");
        }
        List<Path> arquivos = Arrays.stream(args, 6, args.length).map(Path::of).toList();
        for (Path arquivo : arquivos) {
            if (!Files.isRegularFile(arquivo) || !Files.isReadable(arquivo)) {
                throw new IOException("Arquivo inexistente ou ilegível: " + arquivo);
            }
        }
        if (arquivos.stream().map(Path::getFileName).distinct().count() != arquivos.size()) {
            throw new IllegalArgumentException("Os nomes dos arquivos devem ser distintos.");
        }

        Gpu gpu = null;
        String diagnostico = "Desativado pelo modo cpu.";
        if (!modo.equals("cpu")) {
            try {
                long inicio = System.nanoTime();
                gpu = Gpu.abrir();
                diagnostico = gpu.nome() + " (inicialização e compilação: "
                        + (System.nanoTime() - inicio) + " ns)";
            } catch (IOException | RuntimeException | LinkageError erro) {
                if (modo.equals("gpu")) {
                    throw new IllegalStateException("GPU/OpenCL obrigatória neste modo.", erro);
                }
                diagnostico = erro.getClass().getSimpleName() + ": " + erro.getMessage();
                System.err.println("GPU indisponível. Fallback demonstrativo em CPU. " + diagnostico);
            }
        }

        List<ThreadPoolExecutor> pools = new ArrayList<>();
        try (Gpu dispositivo = gpu) {
            List<Metodo> metodos = new ArrayList<>();
            metodos.add(new Metodo("SerialCPU", 1, "MEDIDO", Contagem::serialCPU));
            for (int threads : escalas) {
                var pool = (ThreadPoolExecutor) Executors.newFixedThreadPool(threads);
                pools.add(pool);
                pool.prestartAllCoreThreads();
                metodos.add(new Metodo("ParallelCPU", threads, "MEDIDO",
                        (texto, termo) -> Contagem.parallelCPU(texto, termo, threads, pool)));
            }
            if (dispositivo != null) {
                metodos.add(new Metodo("ParallelGPU", 0, "MEDIDO", dispositivo::parallelGPU));
            } else if (modo.equals("auto")) {
                metodos.add(new Metodo("GPU_FallbackCPU", 1, "DEMONSTRATIVO", Contagem::simularGPU));
            }
            executar(saida, palavra, alvo, repeticoes, aquecimentos, escalas, arquivos, metodos, diagnostico);
        } finally {
            pools.forEach(ThreadPoolExecutor::shutdownNow);
        }
    }

    private static void executar(Path saida, String palavra, int[] alvo, int repeticoes,
                                 int aquecimentos, int[] escalas, List<Path> arquivos,
                                 List<Metodo> metodos, String diagnostico) throws Exception {
        Files.createDirectories(saida);
        StringBuilder ambiente = new StringBuilder();
        ambiente.append("Java: ").append(System.getProperty("java.runtime.version")).append('\n');
        ambiente.append("SO/arquitetura: ").append(System.getProperty("os.name")).append(' ')
                .append(System.getProperty("os.version")).append(" / ")
                .append(System.getProperty("os.arch")).append('\n');
        ambiente.append("Processadores lógicos disponíveis à JVM: ")
                .append(Runtime.getRuntime().availableProcessors()).append('\n');
        ambiente.append("Threads avaliadas: ").append(Arrays.toString(escalas)).append('\n');
        ambiente.append("Repetições: ").append(repeticoes).append("; aquecimentos: ").append(aquecimentos).append('\n');
        ambiente.append("OpenCL (JOCL 2.0.4): ").append(diagnostico).append('\n');
        ambiente.append("Ordem de métodos embaralhada por rodada; semente: 20261201\n");

        Path temporario = Files.createTempFile(saida, "medicoes-", ".tmp");
        Random random = new Random(20261201L);
        try {
            try (PrintWriter csv = new PrintWriter(Files.newBufferedWriter(temporario))) {
                csv.println("arquivo,palavra,tokens,metodo,threads_cpu,rodada,ocorrencias,tempo_ns,status");
                for (Path arquivo : arquivos) {
                    Texto texto = Texto.ler(arquivo);
                    int esperado = Contagem.serialCPU(texto, alvo);
                    byte[] bytes = Files.readAllBytes(arquivo);
                    String hash = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
                    ambiente.append(arquivo.getFileName()).append(" | bytes=").append(bytes.length)
                            .append(" | tokens=").append(texto.quantidade()).append(" | sha256=").append(hash).append('\n');
                    List<Metodo> ordem = new ArrayList<>(metodos);
                    for (int rodada = 1 - aquecimentos; rodada <= repeticoes; rodada++) {
                        Collections.shuffle(ordem, random);
                        for (Metodo metodo : ordem) {
                            Medicao medicao = medir(metodo, texto, alvo);
                            if (medicao.ocorrencias() != esperado) {
                                throw new IllegalStateException(metodo.nome() + " retornou " + medicao.ocorrencias()
                                        + " para " + arquivo + "; esperado: " + esperado);
                            }
                            if (rodada > 0) {
                                csv.printf(Locale.ROOT, "%s,%s,%d,%s,%s,%d,%d,%d,%s%n",
                                        campo(arquivo.getFileName().toString()), campo(palavra), texto.quantidade(), metodo.nome(),
                                        metodo.threads() == 0 ? "" : Integer.toString(metodo.threads()),
                                        rodada, medicao.ocorrencias(), medicao.nanos(), metodo.estado());
                                System.out.printf(Locale.ROOT, "%s | %s%s | rodada %d | %d ocorrências em %.6f ms | %s%n",
                                        arquivo.getFileName(), metodo.nome(),
                                        metodo.threads() == 0 ? "" : " (" + metodo.threads() + " thread(s))",
                                        rodada, medicao.ocorrencias(), medicao.nanos() / 1_000_000.0, metodo.estado());
                            }
                        }
                    }
                }
                if (csv.checkError()) {
                    throw new IOException("Falha na gravação do CSV.");
                }
            }
            Files.move(temporario, saida.resolve("medicoes.csv"), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            Files.writeString(saida.resolve("ambiente.txt"), ambiente);
        } finally {
            Files.deleteIfExists(temporario);
        }
    }

    private static Medicao medir(Metodo metodo, Texto texto, int[] alvo) throws Exception {
        long inicio = System.nanoTime();
        int ocorrencias = metodo.acao().contar(texto, alvo);
        return new Medicao(ocorrencias, System.nanoTime() - inicio);
    }

    private static String campo(String texto) {
        return "\"" + texto.replace("\"", "\"\"") + "\"";
    }

    private static void uso(java.io.PrintStream destino) {
        destino.println("Uso: java -jar busca-paralela-1.0.0.jar "
                + "<auto|gpu|cpu> <pasta-saida> <palavra> <repeticoes> <aquecimentos> <threads CSV> <texto.txt>...");
    }
}
