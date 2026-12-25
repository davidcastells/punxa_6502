all: mandelbrot.bin

clean:
	rm -f mandelbrot.ihx

mandelbrot.ihx: mandelbrot.c
	sdcc -mmos6502 --opt-code-size mandelbrot.c

mandelbrot.bin: mandelbrot.ihx
	sdobjcopy -I ihex -O binary mandelbrot.ihx mandelbrot.bin
