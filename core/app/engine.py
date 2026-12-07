"""Identifiers and evidence references shared by the consultation engine."""
from uuid import uuid4


# 功能：生成小写第四版通用唯一标识，作为接口事件或业务对象编号。
def new_id():
    return str(uuid4())


# 功能：构造事实来源引用，把外部输入编号、来源类型和时间关联起来。
def source_ref(kind, source_id, occurred_at):
    return dict(kind=kind, source_id=source_id, occurred_at=occurred_at,
                field_path=None, record_table=None, version=None)


