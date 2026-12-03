clc;
clear all;
close all;
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% CAPTURA DE SEÑAL EMG CON ESP32 Y ALMACENAMIENTO EN ARCHIVO .dat
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
fs        = 1000;            % 1000 muestras por segundo (EMG útil: 20-450 Hz)
r         = 12;              % bits del ADC del ESP32 (0 - 4095)
duracion  = 5;               % segundos de captura
N         = fs*duracion;     % 5000 muestras
factor    = (2^r)/2 - 1;     % 2047: valor máximo con signo para 12 bits
puerto    = "COM4";          % puerto del ESP32
baudios   = 115200;
archivo   = 'emg.dat';       % archivo de salida (en la carpeta actual)
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%% Adquisición %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
disp('Conectando al ESP32...');
esp32 = serialport(puerto, baudios);
configureTerminator(esp32, "LF");
esp32.Timeout = 20;                  % el ESP32 tarda 5 s en muestrear
flush(esp32);
disp('Presionar Enter para iniciar la captura (contraer el músculo): ');
pause();
write(esp32, "I", "string");         % orden de captura
while true
    linea = readline(esp32);
    if contains(linea, "Inicio de Datos")
        disp('Datos entrantes detectados.');
        break;
    end
end
adc = zeros(N,1);
for i = 1:N
    adc(i) = str2double(readline(esp32));
    if isnan(adc(i))                 % línea dañada: repetir la muestra anterior
        if i > 1, adc(i) = adc(i-1); else, adc(i) = 2048; end
    end
end
clear esp32;
disp('Captura finalizada.');
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%% Normalización %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% El MyoWare entrega la señal montada sobre ~1.65 V (~2048 cuentas).
% Se quita ese offset (media) y se normaliza al rango -1..1, como getaudiodata.
mensaje = (adc - mean(adc))/(factor+1);
mensaje = min(max(mensaje,-1),1);
tiempo  = (0:N-1)'/fs;
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
figure(1)

stem(tiempo, mensaje), grid on
title('EMG muestreada'), xlabel('Tiempo (s)'), ylabel('Amplitud');

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%% Almacenamiento %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% 12 bits no caben en int8: se guarda en int16 (2 bytes por muestra)
datos = round(mensaje*factor);
fid = fopen(archivo, 'w');
fwrite(fid, datos, 'int16');
fclose(fid);
fprintf('Datos guardados en %s (%d muestras, %d bits).\n', archivo, N, r);
