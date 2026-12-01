package br.unifor.busca;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;

final class Contagem {
    private Contagem() {}

    static int serialCPU(Texto texto, int[] alvo) {
        return texto.contar(alvo, 0, texto.quantidade());
    }

    static int parallelCPU(Texto texto, int[] alvo, int threads, ExecutorService pool)
            throws InterruptedException, ExecutionException {
        int tarefas = Math.min(threads, texto.quantidade());
        List<Callable<Integer>> blocos = new ArrayList<>(tarefas);
        for (int i = 0; i < tarefas; i++) {
            int inicio = (int) ((long) i * texto.quantidade() / tarefas);
            int fim = (int) ((long) (i + 1) * texto.quantidade() / tarefas);
            blocos.add(() -> texto.contar(alvo, inicio, fim));
        }
        int total = 0;
        for (var resultado : pool.invokeAll(blocos)) {
            total += resultado.get();
        }
        return total;
    }

    static int simularGPU(Texto texto, int[] alvo) {
        int total = 0;
        for (int inicio = 0; inicio < texto.quantidade();) {
            int fim = inicio + Math.min(Gpu.TOKENS_POR_ITEM, texto.quantidade() - inicio);
            total += texto.contar(alvo, inicio, fim);
            inicio = fim;
        }
        return total;
    }
}
