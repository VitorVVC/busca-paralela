package br.unifor.busca;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import org.jocl.*;
import static org.jocl.CL.*;

final class Gpu implements AutoCloseable {
    static final int TOKENS_POR_ITEM = 32;

    private cl_context contexto;
    private cl_command_queue fila;
    private cl_program programa;
    private cl_kernel kernel;
    private String nome;

    static Gpu abrir() throws IOException {
        setExceptionsEnabled(true);
        int[] quantidade = new int[1];
        clGetPlatformIDs(0, null, quantidade);
        if (quantidade[0] == 0) {
            throw new IllegalStateException("Nenhuma plataforma OpenCL encontrada.");
        }
        cl_platform_id[] plataformas = new cl_platform_id[quantidade[0]];
        clGetPlatformIDs(plataformas.length, plataformas, null);
        for (cl_platform_id plataforma : plataformas) {
            try {
                clGetDeviceIDs(plataforma, CL_DEVICE_TYPE_GPU, 0, null, quantidade);
            } catch (CLException erro) {
                if (erro.getStatus() == CL_DEVICE_NOT_FOUND) {
                    continue;
                }
                throw erro;
            }
            if (quantidade[0] == 0) {
                continue;
            }
            cl_device_id[] dispositivos = new cl_device_id[quantidade[0]];
            clGetDeviceIDs(plataforma, CL_DEVICE_TYPE_GPU, dispositivos.length, dispositivos, null);
            return preparar(plataforma, dispositivos[0]);
        }
        throw new IllegalStateException("Nenhum dispositivo CL_DEVICE_TYPE_GPU encontrado.");
    }

    @SuppressWarnings("deprecation")
    private static Gpu preparar(cl_platform_id plataforma, cl_device_id dispositivo) throws IOException {
        Gpu gpu = new Gpu();
        try (var fonte = Gpu.class.getResourceAsStream("/contar.cl")) {
            if (fonte == null) {
                throw new IOException("Recurso contar.cl ausente no JAR.");
            }
            String codigo = new String(fonte.readAllBytes(), StandardCharsets.UTF_8);
            long[] tamanho = new long[1];
            clGetDeviceInfo(dispositivo, CL_DEVICE_NAME, 0, null, tamanho);
            byte[] nome = new byte[(int) tamanho[0]];
            clGetDeviceInfo(dispositivo, CL_DEVICE_NAME, nome.length, Pointer.to(nome), null);
            gpu.nome = new String(nome, StandardCharsets.UTF_8).trim();

            cl_context_properties propriedades = new cl_context_properties();
            propriedades.addProperty(CL_CONTEXT_PLATFORM, plataforma);
            gpu.contexto = clCreateContext(propriedades, 1, new cl_device_id[]{dispositivo}, null, null, null);
            gpu.fila = clCreateCommandQueue(gpu.contexto, dispositivo, 0, null);
            gpu.programa = clCreateProgramWithSource(gpu.contexto, 1, new String[]{codigo}, null, null);
            try {
                clBuildProgram(gpu.programa, 1, new cl_device_id[]{dispositivo}, "-cl-std=CL1.2", null, null);
            } catch (CLException erro) {
                clGetProgramBuildInfo(gpu.programa, dispositivo, CL_PROGRAM_BUILD_LOG, 0, null, tamanho);
                byte[] log = new byte[(int) tamanho[0]];
                clGetProgramBuildInfo(gpu.programa, dispositivo, CL_PROGRAM_BUILD_LOG, log.length, Pointer.to(log), null);
                throw new IllegalStateException(new String(log, StandardCharsets.UTF_8).trim(), erro);
            }
            gpu.kernel = clCreateKernel(gpu.programa, "contar", null);
            return gpu;
        } catch (IOException | RuntimeException | LinkageError erro) {
            gpu.close();
            throw erro;
        }
    }

    String nome() {
        return nome;
    }

    int parallelGPU(Texto texto, int[] alvo) {
        int tokens = texto.quantidade();
        if (tokens == 0) {
            return 0;
        }
        int itens = 1 + (tokens - 1) / TOKENS_POR_ITEM;
        int[] parciais = new int[itens];
        cl_mem[] buffers = new cl_mem[4];
        try {
            buffers[0] = copiar(texto.caracteres());
            buffers[1] = copiar(texto.limites());
            buffers[2] = copiar(alvo);
            buffers[3] = clCreateBuffer(contexto, CL_MEM_WRITE_ONLY,
                    (long) itens * Sizeof.cl_int, null, null);
            for (int i = 0; i < 3; i++) {
                clSetKernelArg(kernel, i, Sizeof.cl_mem, Pointer.to(buffers[i]));
            }
            inteiro(3, alvo.length);
            inteiro(4, tokens);
            inteiro(5, TOKENS_POR_ITEM);
            clSetKernelArg(kernel, 6, Sizeof.cl_mem, Pointer.to(buffers[3]));
            clEnqueueNDRangeKernel(fila, kernel, 1, null, new long[]{itens}, null, 0, null, null);
            clEnqueueReadBuffer(fila, buffers[3], CL_TRUE, 0, (long) itens * Sizeof.cl_int,
                    Pointer.to(parciais), 0, null, null);
            return Arrays.stream(parciais).sum();
        } finally {
            for (cl_mem buffer : buffers) {
                if (buffer != null) {
                    clReleaseMemObject(buffer);
                }
            }
        }
    }

    private cl_mem copiar(int[] dados) {
        return clCreateBuffer(contexto, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR,
                (long) dados.length * Sizeof.cl_int, Pointer.to(dados), null);
    }

    private void inteiro(int indice, int valor) {
        clSetKernelArg(kernel, indice, Sizeof.cl_int, Pointer.to(new int[]{valor}));
    }

    @Override
    public void close() {
        if (kernel != null) clReleaseKernel(kernel);
        if (programa != null) clReleaseProgram(programa);
        if (fila != null) clReleaseCommandQueue(fila);
        if (contexto != null) clReleaseContext(contexto);
    }
}
