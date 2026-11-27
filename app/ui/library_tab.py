"""奖品池：一份可搜索、可修改的奖品台账。

深色舞台上的奶油色台账，和猜奖品页的奖品票是同一套纸。选中一行
直接回填编辑区，改完点「更新选中」即可，不再弹两个输入框。
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..importer import preview_import, read_names, write_names
from ..library import ProductLibrary, split_aliases
from .dialogs import alert, ask, notify
from .theme import INK, INK_MUTED, display_font, font, readout_font
from .widgets import StagePage

SOURCE_TEXT = {"manual": "手动添加", "import": "txt 导入"}


class LibraryTab(StagePage):
    """奖品池管理页。"""

    library_changed = Signal()

    def __init__(self, library: ProductLibrary, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("libraryRoot")
        self._library = library
        self._build_ui()
        self.refresh_table()

    # ---------- 界面 ----------

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 12)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
        title = QLabel("奖品池")
        title.setObjectName("pageTitle")
        header.addWidget(title)

        self.count_badge = QLabel("0 件")
        self.count_badge.setObjectName("countBadge")
        header.addWidget(self.count_badge, 0, Qt.AlignVCenter)
        header.addStretch(1)

        self.search = QLineEdit()
        self.search.setObjectName("searchEdit")
        self.search.setPlaceholderText("搜索奖品名或别名")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(220)
        self.search.textChanged.connect(lambda *_: self.refresh_table())
        header.addWidget(self.search, 0)

        self.btn_import = QPushButton("导入 txt")
        self.btn_import.setToolTip("选择 txt 文件，一行一个奖品名")
        self.btn_import.clicked.connect(self.on_import)
        header.addWidget(self.btn_import)

        self.btn_export = QPushButton("导出 txt")
        self.btn_export.clicked.connect(self.on_export)
        header.addWidget(self.btn_export)

        layout.addLayout(header)

        editor_row = QHBoxLayout()
        editor_row.setSpacing(8)

        editor = QFrame()
        editor.setObjectName("editorPanel")
        editor_layout = QHBoxLayout(editor)
        editor_layout.setContentsMargins(12, 9, 12, 9)
        editor_layout.setSpacing(8)

        self.editor_title = QLabel("新增奖品")
        self.editor_title.setObjectName("fieldLabel")
        self.editor_title.setFixedWidth(56)
        editor_layout.addWidget(self.editor_title)

        self.edit_name = QLineEdit()
        self.edit_name.setPlaceholderText("奖品名（必填）")
        self.edit_name.setMinimumWidth(150)
        self.edit_name.returnPressed.connect(self.on_add)
        editor_layout.addWidget(self.edit_name, 2)

        self.edit_alias = QLineEdit()
        self.edit_alias.setPlaceholderText("别名，用逗号分隔（如：苹果手机,iphone）")
        self.edit_alias.returnPressed.connect(self.on_add)
        editor_layout.addWidget(self.edit_alias, 3)

        self.btn_add = QPushButton("添加")
        self.btn_add.setObjectName("primary")
        self.btn_add.clicked.connect(self.on_add)
        editor_layout.addWidget(self.btn_add)

        self.btn_update = QPushButton("更新选中")
        self.btn_update.setEnabled(False)
        self.btn_update.clicked.connect(self.on_update)
        editor_layout.addWidget(self.btn_update)

        editor_row.addWidget(editor, 1)

        self.btn_delete = QPushButton("删除选中")
        self.btn_delete.setObjectName("danger")
        self.btn_delete.clicked.connect(self.on_delete)
        editor_row.addWidget(self.btn_delete)

        self.btn_clear = QPushButton("清空奖品池")
        self.btn_clear.setObjectName("ghost")
        self.btn_clear.clicked.connect(self.on_clear)
        editor_row.addWidget(self.btn_clear)

        layout.addLayout(editor_row)

        self.empty_state = QFrame()
        self.empty_state.setObjectName("emptyState")
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.setContentsMargins(20, 20, 20, 20)
        empty_layout.setSpacing(4)
        empty_layout.addStretch(1)
        self.empty_title = QLabel("奖品池还是空的")
        self.empty_title.setObjectName("emptyTitle")
        self.empty_title.setAlignment(Qt.AlignCenter)
        empty_layout.addWidget(self.empty_title)
        self.empty_detail = QLabel("导入一份 txt（一行一个奖品名），或在上方添加第一条。")
        self.empty_detail.setObjectName("emptyDetail")
        self.empty_detail.setAlignment(Qt.AlignCenter)
        self.empty_detail.setWordWrap(True)
        empty_layout.addWidget(self.empty_detail)
        empty_layout.addStretch(1)
        layout.addWidget(self.empty_state, 1)

        self.table = QTableWidget(0, 4)
        self.table.setObjectName("libraryTable")
        self.table.setHorizontalHeaderLabels(["奖品名", "别名", "来源", "更新时间"])
        for column in range(4):
            item = self.table.horizontalHeaderItem(column)
            if item is not None:
                item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.horizontalHeader().setFixedHeight(34)
        self.table.itemSelectionChanged.connect(self.on_selection_changed)

        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.Stretch)
        header_view.setSectionResizeMode(1, QHeaderView.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header_view.setHighlightSections(False)
        header_view.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        layout.addWidget(self.table, 1)

        self.status = QLabel()
        self.status.setObjectName("statusText")
        layout.addWidget(self.status)

    # ---------- 表格刷新 ----------

    def refresh_table(self) -> None:
        keyword = self.search.text().strip().lower()
        items = self._library.items()

        if keyword:
            filtered = [
                item
                for item in items
                if keyword in item.name.lower()
                or any(keyword in alias.lower() for alias in item.aliases)
            ]
        else:
            filtered = items

        self.table.setRowCount(len(filtered))
        for row, item in enumerate(filtered):
            name_item = QTableWidgetItem(item.name)
            name_item.setData(Qt.UserRole, item.name)
            name_item.setFont(display_font(14, 800))
            name_item.setForeground(QColor(INK))
            name_item.setToolTip(item.name)
            self.table.setItem(row, 0, name_item)

            alias_item = QTableWidgetItem("、".join(item.aliases))
            alias_item.setFont(font(None, 12, 400))
            alias_item.setForeground(QColor(INK_MUTED))
            alias_item.setToolTip("、".join(item.aliases))
            self.table.setItem(row, 1, alias_item)

            source_item = QTableWidgetItem(SOURCE_TEXT.get(item.source, item.source))
            source_item.setFont(font(None, 12, 400))
            source_item.setForeground(QColor(INK_MUTED))
            self.table.setItem(row, 2, source_item)

            updated_item = QTableWidgetItem(item.updated_at)
            updated_item.setFont(readout_font(12, 400))
            updated_item.setForeground(QColor(INK_MUTED))
            self.table.setItem(row, 3, updated_item)

        total = len(items)
        self.count_badge.setText(f"{total} 件")
        self.btn_clear.setEnabled(total > 0)
        self.btn_delete.setEnabled(bool(self.selected_names()))

        if not items:
            self._show_empty(
                "奖品池还是空的",
                "导入一份 txt（一行一个奖品名），或在上方添加第一条。",
            )
            self.status.setText("共 0 件奖品")
        elif not filtered:
            self._show_empty(
                "没有匹配的奖品",
                f"没有奖品名或别名包含「{self.search.text().strip()}」。换个关键词试试。",
            )
            self.status.setText(f"共 {total} 件，当前筛选 0 件")
        else:
            self.empty_state.hide()
            self.table.show()
            if keyword:
                self.status.setText(f"共 {total} 件奖品，当前显示 {len(filtered)} 件")
            else:
                self.status.setText(f"共 {total} 件奖品")

        self._reset_editor_if_needed()

    def _show_empty(self, title: str, detail: str) -> None:
        self.empty_title.setText(title)
        self.empty_detail.setText(detail)
        self.table.hide()
        self.empty_state.show()

    def _reset_editor_if_needed(self) -> None:
        if not self.selected_names():
            self.editor_title.setText("新增奖品")
            self.btn_update.setEnabled(False)

    def selected_names(self) -> List[str]:
        names = []
        for row in self.table.selectionModel().selectedRows() if self.table.selectionModel() else []:
            item = self.table.item(row.row(), 0)
            if item:
                names.append(item.text())
        return names

    # ---------- 操作 ----------

    def on_add(self) -> None:
        name = self.edit_name.text().strip()
        if not name:
            alert(self, "还差奖品名", "请输入奖品名。")
            self.edit_name.setFocus()
            return
        if self._library.has_name(name):
            alert(self, "已经在奖品池里", f"奖品「{name}」已经存在。")
            return

        aliases = split_aliases(self.edit_alias.text())
        self._library.add(name, aliases, source="manual")
        self.edit_name.clear()
        self.edit_alias.clear()
        self.refresh_table()
        self.library_changed.emit()
        self.status.setText(f"已添加「{name}」")
        self.edit_name.setFocus()

    def on_update(self) -> None:
        names = self.selected_names()
        if not names:
            alert(self, "先选一条", "请先在表格中选中要修改的奖品。")
            return
        if len(names) > 1:
            alert(self, "一次改一条", "一次只能修改一条，请只选中一行。")
            return

        old_name = names[0]
        if not any(item.name == old_name for item in self._library.items()):
            self.refresh_table()
            return

        new_name = self.edit_name.text().strip()
        if not new_name:
            alert(self, "还差奖品名", "奖品名不能为空。")
            self.edit_name.setFocus()
            return
        if new_name != old_name and self._library.has_name(new_name):
            alert(self, "已经在奖品池里", f"奖品「{new_name}」已经存在。")
            return

        aliases = split_aliases(self.edit_alias.text())
        if not self._library.update(old_name, new_name, aliases):
            alert(self, "修改失败", f"未找到「{old_name}」，可能已被删除。")
            self.refresh_table()
            return
        self.refresh_table()
        self.library_changed.emit()
        if new_name == old_name:
            self.status.setText(f"已更新「{old_name}」")
        else:
            self.status.setText(f"已把「{old_name}」改名为「{new_name}」")

    def on_delete(self) -> None:
        names = self.selected_names()
        if not names:
            alert(self, "先选一条", "请先在表格中选中要删除的奖品。")
            return
        confirmed = ask(
            self,
            "删除奖品",
            f"确定删除选中的 {len(names)} 件奖品吗？\n\n"
            + "\n".join(names[:10])
            + ("\n…" if len(names) > 10 else ""),
            confirm="删除",
            destructive=True,
        )
        if not confirmed:
            return
        for name in names:
            self._library.remove(name)
        self.refresh_table()
        self.library_changed.emit()
        self.status.setText(f"已删除 {len(names)} 件")

    def on_clear(self) -> None:
        if len(self._library) == 0:
            notify(self, "奖品池已经是空的", "不需要清空。")
            return
        confirmed = ask(
            self,
            "清空奖品池",
            f"确定清空全部 {len(self._library)} 件奖品吗？此操作不可撤销。",
            confirm="清空",
            destructive=True,
        )
        if not confirmed:
            return
        self._library.clear()
        self.refresh_table()
        self.library_changed.emit()
        self.status.setText("已清空奖品池")

    def on_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择奖品名 txt 文件", "", "文本文件 (*.txt);;所有文件 (*)"
        )
        if not path:
            return
        try:
            names = read_names(Path(path))
        except Exception as exc:
            alert(self, "导入失败", f"读取文件出错：\n{exc}")
            return

        if not names:
            notify(self, "没有可导入的内容", "文件是空的，或只有注释行。")
            return

        fresh, duplicated = preview_import(names, set(self._library.names()))

        preview_text = (
            f"文件：{Path(path).name}\n\n"
            f"将新增：{len(fresh)} 件\n"
            f"跳过重复：{len(duplicated)} 件\n\n"
            "新增内容预览（前 15 条）：\n"
            + "\n".join(fresh[:15])
            + ("\n…" if len(fresh) > 15 else "")
        )
        confirmed = ask(
            self,
            "导入预览",
            preview_text,
            confirm="导入",
            default_confirm=True,
        )
        if not confirmed:
            return

        added, skipped = self._library.add_many(fresh, source="import")
        self.refresh_table()
        self.library_changed.emit()
        self.status.setText(f"导入完成：新增 {added} 件，跳过 {skipped} 件")
        notify(self, "导入完成", f"新增 {added} 件奖品，跳过 {skipped} 件重复。")

    def on_export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "导出奖品池", "奖品池.txt", "文本文件 (*.txt)"
        )
        if not path:
            return
        try:
            write_names(Path(path), self._library.names())
        except Exception as exc:
            alert(self, "导出失败", f"写入文件出错：\n{exc}")
            return
        self.status.setText(f"已导出 {len(self._library)} 件到 {Path(path).name}")

    def on_selection_changed(self) -> None:
        names = self.selected_names()
        self.btn_delete.setEnabled(bool(names))
        if len(names) != 1:
            self.btn_update.setEnabled(False)
            self.editor_title.setText("新增奖品" if not names else "选了多条")
            return
        current = next((i for i in self._library.items() if i.name == names[0]), None)
        if current:
            self.editor_title.setText("编辑选中")
            self.btn_update.setEnabled(True)
            self.edit_name.setText(current.name)
            self.edit_alias.setText("、".join(current.aliases))
