# Análise comparativa de algoritmos com uso de paralelismo

**Computação Paralela · Ciência da Computação · Universidade de Fortaleza (UNIFOR)**  
**Vitor Vargas Cardoso · Fortaleza, 1 de dezembro de 2026**

## Resumo

Este trabalho compara três implementações Java de uma busca por palavra inteira: uma varredura serial, uma varredura com pool de threads e uma implementação para GPU com OpenCL e JOCL 2.0.4. O experimento usou os três arquivos TXT originais fornecidos no enunciado, cinco tamanhos de pool e 21 repetições por configuração e por texto. As 441 medições produziram contagens idênticas por livro. A melhor mediana da CPU paralela correspondeu a ganhos de 1,84 a 2,51 vezes sobre a versão serial. A GPU Apple M2 Pro executou o kernel e apresentou medianas superiores às do serial quando incluídos os custos de preparação dos buffers, transferência e leitura.

## Introdução

A contagem exata de uma palavra pode ser dividida em buscas independentes sobre partes do texto. Na CPU, um pool permite distribuir essas partes entre threads. Na GPU, um kernel pode atribuir blocos menores a milhares de itens de trabalho. A questão experimental é quanto o tempo de contagem muda conforme o número de threads e se a GPU compensa o custo de enviar os dados e recuperar o resultado para textos desse porte.

## Metodologia

### Corpus e regra de contagem

O experimento usou os três TXT originais fornecidos para a atividade. As contagens incluem os cabeçalhos, índices e rodapés presentes em cada arquivo. Os hashes SHA-256 registrados em `resultados/ambiente.txt` identificam exatamente os arquivos medidos.

| Obra | Arquivo medido | Bytes | Tokens |
| --- | --- | ---: | ---: |
| Moby Dick | MobyDick-217452.txt | 1.276.285 | 222.559 |
| Drácula | Dracula-165307.txt | 890.389 | 166.773 |
| Dom Quixote | DonQuixote-388208.txt | 2.225.840 | 386.784 |

A palavra escolhida foi **a**, presente tanto em *Moby Dick* e *Drácula*, em inglês, quanto em *Dom Quixote*, em espanhol. Cada TXT é lido em UTF-8, convertido para minúsculas com `Locale.ROOT` e normalizado para Unicode NFC. Um token começa com letra ou número e pode conter marcas combinantes. Pontuação, espaços, apóstrofos e hifens separam tokens. A busca exige igualdade do token inteiro, preservando acentos. A busca por `a`, por exemplo, conta o token em `A,` e ignora o caractere dentro de `and`.

### Implementações

- **SerialCPU.** Um laço percorre os tokens e compara comprimento e pontos de código com o alvo.
- **ParallelCPU.** Um `ExecutorService` fixo divide os índices dos tokens em blocos contíguos de tamanhos que diferem em até um token. Cada tarefa devolve seu subtotal. A thread principal soma os resultados. A divisão por índice de token evita perder palavras nas fronteiras.
- **ParallelGPU.** O Java seleciona um dispositivo `CL_DEVICE_TYPE_GPU` e envia os pontos de código, os índices inicial e final dos tokens e o alvo. Cada item do kernel OpenCL processa até 32 tokens e grava um subtotal em posição própria, dispensando operações atômicas. A leitura bloqueante aguarda o kernel e a CPU soma os subtotais.

As três versões usam a mesma representação dos tokens. Se o texto tiver N tokens e o alvo tiver L pontos de código, o pior caso exige O(N × L) comparações. O paralelismo divide esse trabalho, com custos adicionais de agendamento ou movimentação de dados. O kernel usa O(ceil(N/32)) subtotais.

### Protocolo de medição

- **Ambiente.** MacBook Pro com Apple M2 Pro, 16 GB, 10 núcleos de CPU (6 de desempenho e 4 de eficiência), macOS 26.5.2 arm64 e Java 17.0.20.1. O JOCL identificou a GPU como Apple M2 Pro.
- **Configurações.** SerialCPU, ParallelCPU com 1, 2, 4, 8 e 10 threads, e ParallelGPU. O tamanho do pool varia o paralelismo disponível. O sistema operacional decide em quais núcleos cada thread roda.
- **Repetições.** Para cada texto e configuração, 12 rodadas de aquecimento e 21 rodadas medidas. As sete configurações foram embaralhadas a cada rodada com semente fixa. O experimento inteiro usou uma única JVM.
- **Intervalo cronometrado.** `System.nanoTime()` mede a contagem. Leitura do TXT, tokenização, criação dos pools, inicialização e compilação OpenCL ficam fora do intervalo. Para a CPU paralela, a medição inclui submissão, espera e soma. Para a GPU, inclui alocação, cópia para buffers OpenCL, execução, leitura bloqueante, soma e liberação dos buffers. O contexto, a fila e o kernel são reutilizados.
- **Validação.** Cada contagem foi comparada à referência serial e uma implementação independente em Python conferiu o total de tokens, as ocorrências, a integridade dos arquivos por SHA-256 e as repetições do CSV.
- **Estatística.** A mediana resume as 21 amostras. As barras de erro vão do primeiro ao terceiro quartil (Q1 a Q3). O speedup divide a mediana serial pela mediana da configuração comparada. A eficiência do pool divide o speedup pelo número de threads.

## Resultados e Discussão

### Contagem e tempos

A unidade da tabela é milissegundo por contagem. Cada célula de tempo representa a mediana de 21 medições. A GPU foi medida em hardware com o modo estrito `gpu`.

| Configuração | Moby Dick | Drácula | Dom Quixote |
| --- | ---: | ---: | ---: |
| Ocorrências de `a` | 4.805 | 3.012 | 9.934 |
| SerialCPU | 0,254 | 0,200 | 0,575 |
| ParallelCPU · 1 thread | 0,278 | 0,220 | 0,578 |
| ParallelCPU · 2 threads | 0,153 | 0,126 | 0,323 |
| ParallelCPU · 4 threads | 0,145 | 0,099 | 0,229 |
| ParallelCPU · 8 threads | 0,144 | 0,101 | 0,233 |
| ParallelCPU · 10 threads | 0,138 | 0,098 | 0,234 |
| ParallelGPU | 1,425 | 1,103 | 1,754 |

![Figura 1. Mediana e intervalo de Q1 a Q3. As barras verdes mostram as configurações do pool.](graficos/tempos.png)

### Escalabilidade da CPU

Com duas threads, o speedup ficou entre 1,58 e 1,78, equivalente a 79% a 89% de eficiência. Em *Dom Quixote*, quatro threads produziram a menor mediana, com ganho de 2,51 vezes e eficiência de aproximadamente 63%. Em *Moby Dick* e *Drácula*, dez threads produziram as menores medianas, com ganhos de 1,84 e 2,03 vezes. Em *Drácula*, quatro e dez threads ficaram a cerca de 0,0002 ms de distância e atingiram o mesmo speedup arredondado. Nos três livros, os intervalos interquartis de quatro, oito e dez threads se sobrepuseram. As diferenças entre essas configurações foram pequenas diante da variação observada entre rodadas.

![Figura 2. Speedup da CPU em função da quantidade de threads no pool.](graficos/speedup_cpu.png)

### Desempenho da GPU e limites

As medianas da GPU foram **3,05 a 5,61 vezes** as do serial, conforme o texto. A inicialização OpenCL e a compilação do kernel levaram cerca de 103 ms fora das rodadas. Nas rodadas, uma busca isolada já inclui custos de gerenciamento dos buffers, cópias e sincronização. Os tempos agregados são compatíveis com a hipótese de que esses custos pesaram mais que o ganho de distribuir a varredura. O experimento não mede as parcelas separadamente.

Os resultados se referem a uma GPU integrada, uma palavra de busca, um processo Java e três arquivos completos. Os tempos curtos ficam sujeitos a variação de agendamento, aquecimento da JVM e frequência dos núcleos. As rodadas na mesma JVM descrevem a variabilidade dessa sessão. A hierarquia dos métodos pode mudar com outros drivers, textos maiores ou buscas sucessivas que reutilizem buffers na GPU.

## Conclusão

A busca paralela em CPU reduziu o tempo de contagem nas três obras e alcançou ganhos de 1,84 a 2,51 vezes sobre a busca serial. O benefício de aumentar o pool diminuiu conforme o número de threads cresceu. A GPU reproduziu todas as contagens, mas teve tempo total maior que a versão serial no protocolo avaliado. Uma próxima comparação pode medir, separadamente, o processamento do kernel e o custo de transferir os dados, além de testar consultas sucessivas com o texto residente no dispositivo.

## Referências

- JOCL. [Java Bindings for OpenCL](https://github.com/gpu/JOCL). Dependência Maven `org.jocl:jocl:2.0.4`.
- Khronos Group. [OpenCL Registry e especificações](https://registry.khronos.org/OpenCL/). O kernel usa OpenCL C 1.2.
- Project Gutenberg. Herman Melville, [Moby Dick, eBook 2701](https://www.gutenberg.org/ebooks/2701).
- Project Gutenberg. Bram Stoker, [Dracula, eBook 345](https://www.gutenberg.org/ebooks/345).
- Project Gutenberg. Miguel de Cervantes, [Don Quijote, eBook 2000](https://www.gutenberg.org/ebooks/2000). Edição em espanhol.

## Anexos

### A. Compilar e executar

Na raiz do projeto, use JDK 17 ou superior e Maven 3.9+. O Maven baixa o JOCL 2.0.4 e gera um JAR executável que inclui a biblioteca Java, seus binários nativos e o kernel. A primeira compilação precisa acessar o Maven Central.

```bash
mvn clean package
java -jar target/busca-paralela-1.0.0.jar --help
```

O comando abaixo repete o experimento em outra pasta, preservando os CSVs entregues. No terminal PowerShell, troque a barra invertida de continuação por crase e passe os caminhos dos TXT explicitamente.

```bash
java -jar target/busca-paralela-1.0.0.jar \
  gpu nova-execucao a 21 12 1,2,4,8,10 dados/*.txt
```

A ordem dos argumentos é modo, pasta de saída, palavra, repetições, aquecimentos, tamanhos dos pools e um ou mais TXT. O programa imprime a contagem e o tempo por rodada, salva os tempos em nanossegundos e aceita pelo menos três repetições. Aspas protegem caminhos que contêm espaços.

- **`gpu`.** Exige GPU OpenCL real. Uma falha de inicialização interrompe a execução com diagnóstico.
- **`auto`.** Tenta executar na GPU. Se a inicialização falhar, executa o particionamento do kernel em CPU, de forma sequencial, e registra `GPU_FallbackCPU` com status `DEMONSTRATIVO`. O resumo deixa o speedup em branco e os gráficos omitem essa série. Uma falha após a inicialização interrompe a rodada para preservar a integridade da comparação.
- **`cpu`.** Roda apenas SerialCPU e ParallelCPU, inclusive em máquinas sem OpenCL.

### B. Configurar JOCL e OpenCL

- **macOS.** O sistema fornece o framework OpenCL. Use um JDK com arquitetura compatível com a máquina. O artefato 2.0.4 inclui bibliotecas nativas para Apple Silicon e Intel. Se a GPU não aparecer em um ambiente restrito, tente a execução em um terminal local com acesso ao dispositivo.
- **Linux x86-64.** Instale o carregador OpenCL ICD e o runtime do fabricante da GPU. O carregador sozinho pode listar zero dispositivos. Com `clinfo`, confirme que há um dispositivo do tipo GPU e suporte ao OpenCL C 1.2.
- **Windows x86-64.** Instale o driver que inclui OpenCL para sua GPU e use um JDK de 64 bits. Após atualizar o driver, reabra o terminal antes de repetir o teste.
- **Arquiteturas sem binário no artefato.** Use um binário nativo compatível com JOCL 2.0.4 ou compile a dependência nessa arquitetura conforme o projeto JOCL. O modo `cpu` dispensa a inicialização do OpenCL.

O JOCL 2.0.4 inclui binários nativos para macOS arm64/x86-64, Linux x86-64 e Windows x86-64. O driver OpenCL continua sendo fornecido pelo sistema ou fabricante.

### C. Repetir com os originais em um terminal sem expansão de curingas

Os três TXT originais estão em `dados/`. O comando abaixo explicita os nomes e usa o modo `auto`, que permite executar o experimento mesmo quando a GPU não está disponível.

```bash
java -jar target/busca-paralela-1.0.0.jar \
  auto originais a 21 12 1,2,4,8,10 \
  dados/MobyDick-217452.txt dados/Dracula-165307.txt \
  dados/DonQuixote-388208.txt
```

### D. Gerar gráficos, verificar resultados e exportar PDF

Use Python 3.10+ e instale as dependências, de preferência em um ambiente virtual. Os gráficos e o CSV resumido podem ser regenerados a partir de qualquer execução produzida pelo projeto. Para atualizar o PDF com uma nova execução, revise os números e o texto do README e regenere as figuras referenciadas.

```bash
python3 -m pip install -r requirements.txt
python3 scripts/analisar.py resultados/medicoes.csv graficos
python3 scripts/verificar.py target/busca-paralela-1.0.0.jar \
  --resultados resultados/medicoes.csv
python3 scripts/gerar_pdf.py
```

O verificador testa maiúsculas, caracteres acentuados, limites de token, palavra ausente e arquivo vazio. Acrescente `--modo gpu` para validar esses casos com OpenCL. O fluxo no GitHub Actions compila o projeto e executa os testes em CPU.

### E. Arquivos de entrega

- [Medições brutas](resultados/medicoes.csv) com arquivo, palavra, número de tokens, método, threads de CPU, rodada, ocorrências, tempo em ns e status. O campo de threads de CPU fica vazio para GPU.
- [Resumo estatístico](resultados/resumo.csv) com mediana, média, quartis, mínimo, máximo, speedup e eficiência. Os CSVs usam vírgula como separador e ponto decimal.
- [Ambiente e hashes](resultados/ambiente.txt) e [saída da execução](resultados/execucao.log).
- [PDF do README](output/pdf/README.pdf), gerado a partir deste Markdown.
- Código das implementações. [SerialCPU e ParallelCPU](src/main/java/br/unifor/busca/Contagem.java), [integração ParallelGPU/JOCL](src/main/java/br/unifor/busca/Gpu.java), [kernel OpenCL](src/main/resources/contar.cl) e [programa de medição](src/main/java/br/unifor/busca/Benchmark.java). As edições em `dados/` conservam os avisos do Project Gutenberg. Consulte as respectivas condições de redistribuição antes de publicar os TXT.

### F. Repositório no GitHub

[VitorVVC/busca-paralela — código, dados e resultados](https://github.com/VitorVVC/busca-paralela)

Endereço: https://github.com/VitorVVC/busca-paralela
