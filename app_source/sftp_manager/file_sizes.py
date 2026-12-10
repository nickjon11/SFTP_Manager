from PySide6.QtWidgets import QTableWidgetItem
from PySide6.QtCore import Qt

def format_size(n):
    value=float(n)
    for unit in ('B','KB','MB','GB','TB'):
        if value<1024 or unit=='TB':return f'{value:.2f}'.rstrip('0').rstrip('.')+' '+unit if unit!='B' else f'{n:,} B'
        value/=1024
class SizeItem(QTableWidgetItem):
    def __init__(self,n):
        super().__init__('—' if n<0 else format_size(n));self.setData(Qt.ItemDataRole.UserRole,n)
        if n>=0:self.setToolTip(f'{n:,} bytes')
    def __lt__(self,other):return self.data(Qt.ItemDataRole.UserRole)<other.data(Qt.ItemDataRole.UserRole)
