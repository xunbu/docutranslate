# SPDX-FileCopyrightText: 2025 QinHan
# SPDX-License-Identifier: MPL-2.0
from typing import Literal

ConvertEngineType = Literal["identity", "mineru", "mineru_deploy", "ollama_ocr"]

MD2DocxEngineType = Literal["python", "pandoc", "auto"] | None