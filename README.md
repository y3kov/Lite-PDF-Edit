# Lite PDF Edit

**Бесплатный редактор PDF для Windows x64.** Исправляйте текст прямо на странице, заполняйте поля форм и сохраняйте страницы в PNG или JPEG. Программа работает локально, без установки и регистрации.

[**Скачать для Windows x64**](https://github.com/y3kov/Lite-PDF-Edit/releases/download/v2.0.0-beta.1/Lite-PDF-Edit-Windows-x64.exe) · [Все версии](https://github.com/y3kov/Lite-PDF-Edit/releases) · [English](#english) · [Сообщить об ошибке](https://github.com/y3kov/Lite-PDF-Edit/issues/new)

![Окно Lite PDF Edit с выделенным словом в программе фотовстречи](assets/preview.png)

## Первые шаги

1. Скачайте `Lite-PDF-Edit-Windows-x64.exe` из [Releases](https://github.com/y3kov/Lite-PDF-Edit/releases). Это бета-версия без цифровой подписи. Для проверки файла сравните результат `Get-FileHash .\Lite-PDF-Edit-Windows-x64.exe` с `SHA256SUMS.txt` в том же выпуске.
2. Запустите EXE и перетащите PDF в окно. Для готовой сборки Python не нужен.
3. В режиме **Текст** щёлкните по строке или текстовому полю формы. Исправьте текст и нажмите **Enter**. Для многострочного блока используйте **Ctrl + Enter**.
4. Нажмите **Ctrl + S** и выберите имя копии. Следующие сохранения обновят её. Проверьте результат перед отправкой документа.

## Режимы

| Инструмент | Когда использовать |
| --- | --- |
| Текст | Исправить строку или значение поля PDF-формы |
| Абзац | Перенести строки внутри блока с одинаковым оформлением |
| Добавить | Щёлкнуть по свободному месту или обвести рамку для нового текста |
| Скан | Закрыть область белым фоном и вписать новый текст |
| Рука | Перемещать страницу левой кнопкой мыши |
| PNG / JPG | Экспортировать текущую страницу или весь документ с разрешением от 96 до 600 DPI |

## Управление

| Клавиши | Действие |
| --- | --- |
| Ctrl + O / Ctrl + S / Ctrl + Shift + S | Открыть / сохранить / сохранить как |
| Ctrl + Z / Ctrl + Y | Отменить / повторить |
| Ctrl + колёсико / Ctrl + 0 | Масштаб под курсором / вся страница |
| Средняя кнопка мыши | Перемещение страницы |
| Page Up / Page Down | Предыдущая / следующая страница |
| Esc | Отменить текущую правку |

### Ограничения бета-версии

- Редактор работает с горизонтальным текстом. Разметка PDF фиксирована. Блоки не перетекают между страницами, а шрифт замены может отличаться от оригинала.
- Режим «Скан» работает вручную, без OCR. Не используйте его для безопасного удаления конфиденциальной информации.
- PDF с паролем не поддерживаются. Изменения могут нарушить действительность электронной подписи.
- Для сообщения об ошибке используйте обезличенный пример. Не прикладывайте личные документы к публичным обсуждениям.

## English

Lite PDF Edit is a free, offline PDF editor for Windows x64 with a **Russian interface**. [Download the portable EXE](https://github.com/y3kov/Lite-PDF-Edit/releases), drop a PDF into the window, click a line or form field, edit it, then press Enter and Ctrl+S. The first save creates a separate copy.

The editor supports fixed-area paragraph editing, manual scan corrections and PNG/JPEG export. It does not perform OCR or reflow content across pages. Fonts may differ. The beta executable is unsigned. Check its SHA-256 against the release checksums.

## Сборка из исходников / Build from source

Windows x64 · Python 3.12 with Tcl/Tk · PowerShell

```powershell
git clone https://github.com/y3kov/Lite-PDF-Edit.git
cd Lite-PDF-Edit
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe src\Lite_PDF_edit.py
```

After closing the editor, build the portable executable and license archive.

```powershell
.\.venv\Scripts\python.exe tools\build.py
```

Output files appear in `dist\`. Tests generate their own PDFs in memory. [GitHub Actions](https://github.com/y3kov/Lite-PDF-Edit/actions) builds on pushes to main and pull requests. Pushing a version tag such as `v2.0.0-beta.2` publishes a release after a successful build.

## License

[GNU AGPL version 3](LICENSE) · [Third-party notices](THIRD_PARTY.md) · [Changelog](CHANGELOG.md)
