# Third-Party Notices — ClipForge

ClipForge memakai komponen pihak ketiga. File ini wajib ikut disertakan bila
aplikasi dijual, dibundel, atau didistribusikan ulang.

## 1. Font (disertakan di `static/fonts/`)

Kedua font di bawah ini dilisensikan dengan **SIL Open Font License 1.1**.
Teks lisensi lengkap ada di bagian 5.

| File | Font | Copyright |
| --- | --- | --- |
| `inter-latin.woff2` | Inter | Copyright (c) 2016 The Inter Project Authors (https://github.com/rsms/inter) |
| `plus-jakarta-sans-latin.woff2` | Plus Jakarta Sans | Copyright 2020 The Plus Jakarta Sans Project Authors (https://github.com/tokotype/PlusJakartaSans) |

## 2. Model deteksi wajah (disertakan di `models/`)

`face_detection_yunet_2023mar.onnx` — YuNet, dari
[OpenCV Zoo](https://github.com/opencv/opencv_zoo).

```
MIT License

Copyright (c) 2020 Shiqi Yu <shiqi.yu@gmail.com>

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 3. Dependensi Python (dipasang dari PyPI oleh pengguna)

ClipForge tidak membundel paket-paket ini; `run.bat` memasangnya dari PyPI.
Daftar ini untuk transparansi lisensi:

| Paket | Lisensi |
| --- | --- |
| fastapi | MIT |
| starlette | BSD-3-Clause |
| uvicorn | BSD-3-Clause |
| python-multipart | Apache-2.0 |
| yt-dlp | Unlicense |
| faster-whisper | MIT |
| ctranslate2 | MIT |
| tokenizers | Apache-2.0 |
| huggingface-hub | Apache-2.0 |
| onnxruntime | MIT |
| opencv-python-headless | Apache-2.0 |
| numpy | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| av (PyAV) | BSD-3-Clause |

Model Whisper diunduh saat pertama kali dipakai dari Hugging Face
(`Systran/faster-whisper-*`, turunan dari bobot OpenAI Whisper, lisensi MIT).

## 4. FFmpeg

FFmpeg **tidak** dibundel di repo ini. `run.bat` hanya memeriksa keberadaan
`ffmpeg` di PATH dan menyarankan `winget install Gyan.FFmpeg`.

Build Gyan.dev "full" memakai **GPLv3** (`--enable-gpl --enable-version3`,
termasuk libx264/libx265). Artinya:

- Kalau ClipForge hanya memanggil ffmpeg yang dipasang pengguna sendiri,
  ClipForge tidak mendistribusikan ffmpeg.
- Kalau Anda membundel ffmpeg bersama produk yang dijual, Anda wajib memenuhi
  GPLv3: sertakan lisensi, tawarkan source code yang sesuai (termasuk modifikasi),
  dan jangan menambahkan pembatasan yang melanggar GPL.
- Alternatif komersial: minta pengguna memasang ffmpeg sendiri, atau gunakan
  build ffmpeg LGPL tanpa komponen GPL (tanpa libx264/libx265) dan encode
  dengan codec yang tersedia.

## 5. SIL Open Font License 1.1

```
-----------------------------------------------------------
SIL OPEN FONT LICENSE Version 1.1 - 26 February 2007
-----------------------------------------------------------

PREAMBLE
The goals of the Open Font License (OFL) are to stimulate worldwide
development of collaborative font projects, to support the font creation
efforts of academic and linguistic communities, and to provide a free and
open framework in which fonts may be shared and improved in partnership
with others.

The OFL allows the licensed fonts to be used, studied, modified and
redistributed freely as long as they are not sold by themselves. The
fonts, including any derivative works, can be bundled, embedded,
redistributed and/or sold with any software provided that any reserved
names are not used by derivative works. The fonts and derivatives,
however, cannot be released under any other type of license. The
requirement for fonts to remain under this license does not apply
to any document created using the fonts or their derivatives.

DEFINITIONS
"Font Software" refers to the set of files released by the Copyright
Holder(s) under this license and clearly marked as such. This may
include source files, build scripts and documentation.

"Reserved Font Name" refers to any names specified as such after the
copyright statement(s).

"Original Version" refers to the collection of Font Software components as
distributed by the Copyright Holder(s).

"Modified Version" refers to any derivative made by adding to, deleting,
or substituting -- in part or in whole -- any of the components of the
Original Version, by changing formats or by porting the Font Software to a
new environment.

"Author" refers to any designer, engineer, programmer, technical
writer or other person who contributed to the Font Software.

PERMISSION & CONDITIONS
Permission is hereby granted, free of charge, to any person obtaining
a copy of the Font Software, to use, study, copy, merge, embed, modify,
redistribute, and sell modified and unmodified copies of the Font
Software, subject to the following conditions:

1) Neither the Font Software nor any of its individual components,
in Original or Modified Versions, may be sold by itself.

2) Original or Modified Versions of the Font Software may be bundled,
redistributed and/or sold with any software, provided that each copy
contains the above copyright notice and this license. These can be
included either as stand-alone text files, human-readable headers or
in the appropriate machine-readable metadata fields within text or
binary files as long as those fields can be easily viewed by the user.

3) No Modified Version of the Font Software may use the Reserved Font
Name(s) unless explicit written permission is granted by the corresponding
Copyright Holder. This restriction only applies to the primary font name as
presented to the users.

4) The name(s) of the Copyright Holder(s) or the Author(s) of the Font
Software shall not be used to promote, endorse or advertise any
Modified Version, except to acknowledge the contribution(s) of the
Copyright Holder(s) and the Author(s) or with their explicit written
permission.

5) The Font Software, modified or unmodified, in part or in whole,
must be distributed entirely under this license, and must not be
distributed under any other license. The requirement for fonts to
remain under this license does not apply to any document created
using the Font Software.

TERMINATION
This license becomes null and void if any of the above conditions are
not met.

DISCLAIMER
THE FONT SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO ANY WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT
OF COPYRIGHT, PATENT, TRADEMARK, OR OTHER RIGHT. IN NO EVENT SHALL THE
COPYRIGHT HOLDER BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
INCLUDING ANY GENERAL, SPECIAL, INDIRECT, INCIDENTAL, OR CONSEQUENTIAL
DAMAGES, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF THE USE OR INABILITY TO USE THE FONT SOFTWARE OR FROM
OTHER DEALINGS IN THE FONT SOFTWARE.
```

## 6. Catatan penggunaan konten

ClipForge mengunduh video dari YouTube/TikTok/Instagram/Facebook lewat yt-dlp.
Pengguna bertanggung jawab mematuhi Terms of Service platform dan hak cipta
atas konten yang diproses. Cantumkan catatan ini di halaman produk/EULA.
