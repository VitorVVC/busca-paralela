package br.unifor.busca;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.text.Normalizer;
import java.util.Arrays;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

record Texto(int[] caracteres, int[] limites) {
    private static final Pattern PALAVRA = Pattern.compile("[\\p{L}\\p{N}][\\p{L}\\p{M}\\p{N}]*");

    static Texto ler(Path caminho) throws IOException {
        String texto = normalizar(Files.readString(caminho));
        Matcher matcher = PALAVRA.matcher(texto);
        int[] caracteres = new int[texto.length()];
        int[] limites = new int[texto.length() + 1];
        int posicao = 0;
        int tokens = 0;
        while (matcher.find()) {
            for (int i = matcher.start(); i < matcher.end();) {
                int codigo = texto.codePointAt(i);
                caracteres[posicao++] = codigo;
                i += Character.charCount(codigo);
            }
            limites[++tokens] = posicao;
        }
        return new Texto(Arrays.copyOf(caracteres, posicao), Arrays.copyOf(limites, tokens + 1));
    }

    static int[] alvo(String palavra) {
        String canonica = normalizar(palavra.strip());
        if (!PALAVRA.matcher(canonica).matches()) {
            throw new IllegalArgumentException("Informe exatamente uma palavra formada por letras ou números.");
        }
        return canonica.codePoints().toArray();
    }

    private static String normalizar(String texto) {
        return Normalizer.normalize(texto.toLowerCase(Locale.ROOT), Normalizer.Form.NFC);
    }

    int quantidade() {
        return limites.length - 1;
    }

    int contar(int[] alvo, int inicio, int fim) {
        int total = 0;
        for (int token = inicio; token < fim; token++) {
            int posicao = limites[token];
            if (limites[token + 1] - posicao != alvo.length) {
                continue;
            }
            int i = 0;
            while (i < alvo.length && caracteres[posicao + i] == alvo[i]) {
                i++;
            }
            if (i == alvo.length) {
                total++;
            }
        }
        return total;
    }
}
