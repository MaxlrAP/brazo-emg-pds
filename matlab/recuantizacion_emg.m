clc;
clear all;
close all;
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% RECUANTIZACIÓN POR BLOQUES DE LA SEÑAL EMG
% (equivalente a recua_02_20261.m, con los datos de captura_emg.m)
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
fs  = 1000;     % 1000 muestras por segundo
r   = 12;       % r: número de bits original (ADC del ESP32)
rp  = 6;        % rp: número de bits para la recuantización
rfe = 6;        % rfe: número de bits del factor de escala
T_bloque = 0.2; % 200 ms por bloque (misma ventana que usa el clasificador)
archivo_in  = 'emg.dat';
archivo_out = 'emg_recua.dat';
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%% Lectura %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
fid = fopen(archivo_in, 'r');
datos = fread(fid, 'int16');
fclose(fid);
factor  = (2^r)/2 - 1;               % 2047
mensaje = datos/factor;              % de vuelta al rango -1..1
%%%%%%%%%%%%%%%%%%%%%%%%%%%% Bloques %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
Muestras_Bloque = round(T_bloque*fs);                         % 200 muestras
Nbloques = floor(length(mensaje)/Muestras_Bloque);            % 25 bloques en 5 s
TAM = Nbloques*Muestras_Bloque;
x = mensaje(1:TAM);                  % se descartan muestras sobrantes
%%%%%%%%%%%%%%%%%%%%%%%%% Transmisión (codificación) %%%%%%%%%%%%%%%%%%%%%%%%
Qp  = 2^(rp-1) - 1;                  % 31: máximo entero con signo de rp bits
Qfe = 2^rfe - 1;                     % 63: el factor es positivo, se usan los 6 bits
fe     = zeros(Nbloques,1);
fe_cod = zeros(Nbloques,1);
yp     = zeros(TAM,1);
for i = 1:Nbloques
    inicio = (i-1)*Muestras_Bloque + 1;
    fin    = i*Muestras_Bloque;
    fe(i)  = max(abs(x(inicio:fin)));             % factor de escala del bloque
    fe_cod(i) = max(ceil(fe(i)*Qfe), 1);          % factor cuantizado a rfe bits (0..63)
    fe_q   = fe_cod(i)/Qfe;                       % lo que realmente conoce el receptor
    yp(inicio:fin) = round(x(inicio:fin)*Qp/fe_q);  % muestras de rp bits (-31..31)
end
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%% Almacenamiento %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% Formato: [Nbloques (uint16)] [fe_cod (uint8 x Nbloques)] [yp (int8 x TAM)]
fid = fopen(archivo_out, 'w');
fwrite(fid, Nbloques, 'uint16');
fwrite(fid, fe_cod, 'uint8');
fwrite(fid, yp, 'int8');
fclose(fid);
fprintf('Datos recuantizados guardados en %s\n', archivo_out);
%%%%%%%%%%%%%%%%%%%%%%%%%% Recepción (decodificación) %%%%%%%%%%%%%%%%%%%%%%%
% Se lee el archivo recuantizado, como lo haría el receptor
fid = fopen(archivo_out, 'r');
Nb    = fread(fid, 1, 'uint16');
fe_rx = fread(fid, Nb, 'uint8');
yp_rx = fread(fid, inf, 'int8');
fclose(fid);
y = zeros(TAM,1);
for i = 1:Nb
    inicio = (i-1)*Muestras_Bloque + 1;
    fin    = i*Muestras_Bloque;
    y(inicio:fin) = yp_rx(inicio:fin)*(fe_rx(i)/Qfe)/Qp;
end
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%% Error por RQ %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
error_rq = x - y;
E_error = sum(error_rq.^2);
E_x     = sum(x.^2);
SNR   = 10*log10(E_x/max(E_error,1e-10))
Fcomp = (TAM*r)/(Nbloques*rfe + TAM*rp)
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%% Gráficas %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
t = (0:TAM-1)'/fs;
figure(1)
subplot(3,1,1), plot(t, x), grid on
title(sprintf('EMG original (%d bits)', r)), ylabel('Amplitud');
subplot(3,1,2), plot(t, y), grid on
title(sprintf('EMG recuantizada (%d bits + factor de %d bits por bloque de %d ms)', ...
      rp, rfe, Muestras_Bloque*1000/fs)), ylabel('Amplitud');
subplot(3,1,3), plot(t, error_rq), grid on
title(sprintf('Error de recuantización  (SNR = %.1f dB)', SNR));
xlabel('Tiempo (s)'), ylabel('Amplitud');

figure(2)                                        % detalle de un bloque
k = (1:Muestras_Bloque) + floor(Nbloques/2)*Muestras_Bloque;
stem(t(k), x(k), 'filled'), hold on, stairs(t(k), y(k), 'r', 'LineWidth', 1.2), grid on
legend('Original', 'Recuantizada'), xlabel('Tiempo (s)')
title('Detalle de un bloque de 200 ms');
%%%%%%%%%%%%%%%%%%%%%%%%%% SNR vs número de bits %%%%%%%%%%%%%%%%%%%%%%%%%%%%
% Repite la recuantización (sin guardar archivo) para varios rp
rp_lista = 2:10;
SNR_lista = zeros(size(rp_lista));
for n = 1:length(rp_lista)
    Qn = 2^(rp_lista(n)-1) - 1;
    yn = zeros(TAM,1);
    for i = 1:Nbloques
        idx  = (i-1)*Muestras_Bloque + (1:Muestras_Bloque);
        fe_q = fe_cod(i)/Qfe;
        yn(idx) = round(x(idx)*Qn/fe_q)*fe_q/Qn;
    end
    SNR_lista(n) = 10*log10(E_x/max(sum((x-yn).^2),1e-10));
end
figure(3)
plot(rp_lista, SNR_lista, 'o-', 'LineWidth', 1.2), grid on
xlabel('Bits por muestra (rp)'), ylabel('SNR (dB)')
title('SNR de la recuantización por bloques vs número de bits');
