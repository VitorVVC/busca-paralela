__kernel void contar(__global const int *caracteres,
                     __global const int *limites,
                     __global const int *alvo,
                     const int tamanho_alvo,
                     const int tokens,
                     const int tokens_por_item,
                     __global int *parciais) {
    const size_t item = get_global_id(0);
    const int inicio = (int)(item * (size_t)tokens_por_item);
    const int fim = inicio + min(tokens_por_item, tokens - inicio);

    int total = 0;
    for (int token = inicio; token < fim; token++) {
        const int posicao = limites[token];
        if (limites[token + 1] - posicao != tamanho_alvo) {
            continue;
        }
        int i = 0;
        while (i < tamanho_alvo && caracteres[posicao + i] == alvo[i]) {
            i++;
        }
        total += (i == tamanho_alvo);
    }
    parciais[item] = total;
}
