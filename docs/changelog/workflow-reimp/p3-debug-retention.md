# P3 debug 审计手动保留策略（TC-P3-09）

本功能只有显式宿主清理函数，没有 scheduler、后台线程或启动时清理。
`WORKFLOW_DEBUG_RUN_TTL` 是正整数天数，默认 **7**；空串、0、负数及非整数
会在配置加载时报错。release 与 single_node 无到期清理策略。

## 宿主调用

运营人员先确认批准的数据库 URL、数据库名、用户和 UTC 截止时刻，再在专用维护
worker 中建立新的同步 SQLModel Session。不要复用请求 Session 或已有事务。
PostgreSQL 隔离级别必须是 `READ COMMITTED`，显式调用：

```python
from datetime import UTC, datetime, timedelta
from sqlmodel import Session, create_engine
from app.core.config import settings
from app.services.workflow.run_retention import delete_expired_debug_runs

# approved_database_url 由运营人员显式提供，不使用环境默认开发库。
engine = create_engine(approved_database_url, isolation_level="READ COMMITTED")
with Session(engine) as session:
    deleted_root_count = delete_expired_debug_runs(
        session,
        now=datetime.now(UTC),
        ttl=timedelta(days=settings.WORKFLOW_DEBUG_RUN_TTL),
    )
```

返回值是删除的根树数量，不是运行行数。异常会回滚整笔事务（含已经触发的节点级联），
记录 `workflow_debug_retention_failed` 并向调用方抛出。零匹配返回 0。
时间以 `TIMESTAMPTZ` 比较，函数要求带时区的 `now` 并转换为 UTC；SQL 的
`:cutoff` 必须绑定带时区的 datetime，且与 `now - timedelta(days=TTL)` 相同。
截止时刻相等的根保留，只有严格 `< cutoff` 的根符合时间条件；子运行不单独按年龄删。

## 维护前置条件和事务边界

先停止接收新运行并排空所有审计生产者、在途写入及重试；维护后不得恢复、重放或
回填已删除的旧 run ID。正常已完成根的子流执行已结束，但 best-effort 审计可能不完整，
不能仅凭运行表状态假设没有外部迟到写入。此维护不新增恢复功能。

函数和下列 SQL 均先取 `workflow_runs` 的 `SHARE ROW EXCLUSIVE` 表锁，再检查
资格，因此并发 INSERT / UPDATE / DELETE（包括尚不存在的子行）在事务期间被串行化；
等待锁时已提交的运行写入由后续 READ COMMITTED 查询可见。它会短暂阻塞**整个运行表**
的写入，普通读取仍可继续；不要在持锁时等待长时间人工操作。先在隔离库演练并评估规模，
操作员可按维护窗口设置 `lock_timeout` / `statement_timeout`，超时按失败回滚。

根必须 `parent_run_id IS NULL` 且 `root_run_id = run_id` 或 NULL（旧根）。按
`root_run_id` 或 `parent_run_id` 的任一关联递归扩展，`UNION` 去重保证异常环也终止。
整树每个 run 必须为 `mode=debug` 且 `status IN ('success','failed')`；running、未知
状态、release、single_node 或其他非 debug 后代都阻止整树清理。孤立子记录不冒充根。

资格检查还要求：树中每个成员的 root/parent 引用若指向**真实存在**的运行行，该行必须
也在本候选树闭包内。任何指向树外祖先的交叉归属都让整棵候选树保留，不能只跳过共享
子行而删除其他成员。例如 C.root_run_id=A、C.parent_run_id=B，A/B 是两个实际根，
则两个候选树都保留，即使 A/B 均已过期且完成，也须先修复归属再清理。运行中、release
或新鲜的 B 同样不能经 A 间接丢失后代。不存在的祖先 ID 不构成冲突，允许 best-effort
审计缺口；树内已有行的引用环由 UNION 去重终止。此约束与上述后代扩展共同保证删除
集合不与任何保留的现存运行共享祖先边。

`root_run_id` / `parent_run_id` 是普通字符串，没有 FK。因此表锁只保证**本事务内**
没有幽灵子运行插入，不保证提交后任意新写入不会成为孤儿；维护前置条件是必要约束。
不在 recorder 写入路径增加祖先存在性门禁，不改变父审计失败后的 best-effort 子记录行为。
`workflow_node_runs.run_id` 才有 FK `ON DELETE CASCADE`，随删除的每个运行清除节点行；
不显式清空节点表，不影响保留树中的节点。

## 同谓词预览与手动 SQL

以下只是一份操作模板，本计划未授权或执行生产清理。运营人员必须显式提供批准的 URL
和 cutoff，并在连接后核对 `SELECT current_database(), current_user`；不要直接采用
应用默认 URL。先在一次性隔离库执行这份演练，默认末尾 **ROLLBACK**，观察预览与 DELETE
计数。真正执行时，确认批准目标、截止时刻和预览根 ID/数量后才将最后一行改成 COMMIT。
若预览需要较长审阅，应先 ROLLBACK，批准后重新执行同一完整事务并核对新预览。

以下 `:cutoff` 是 SQLAlchemy 绑定参数，不是直接插值 SQL。如果用 psql，显式传
`-X -v ON_ERROR_STOP=1 -v cutoff=批准的UTC时间`，将唯一的 `:cutoff` 替换为
`CAST(:'cutoff' AS timestamptz)`；URL 同样必须显式传入。事务内临时表只保存同一
资格查询结果，预览和 DELETE 从同一集合取值，避免两套谓词漂移。

```sql
BEGIN ISOLATION LEVEL READ COMMITTED;
LOCK TABLE workflow_runs IN SHARE ROW EXCLUSIVE MODE;
CREATE TEMP TABLE retention_members ON COMMIT DROP AS
WITH RECURSIVE tree(root_id, run_id, mode, status) AS (
    SELECT run_id, run_id, mode, status
    FROM workflow_runs
    WHERE mode = 'debug' AND created_at < :cutoff
      AND parent_run_id IS NULL
      AND (root_run_id = run_id OR root_run_id IS NULL)
    UNION
    SELECT tree.root_id, child.run_id, child.mode, child.status
    FROM tree JOIN workflow_runs AS child
      ON child.parent_run_id = tree.run_id OR child.root_run_id = tree.run_id
), completed AS (
    SELECT root_id FROM tree GROUP BY root_id
    HAVING bool_and(mode = 'debug' AND status IN ('success', 'failed'))
), eligible AS (
    SELECT completed.root_id FROM completed
    WHERE NOT EXISTS (
        SELECT 1 FROM tree AS member
        JOIN workflow_runs AS run_row ON run_row.run_id = member.run_id
        JOIN workflow_runs AS ancestor
          ON ancestor.run_id IN (run_row.parent_run_id, run_row.root_run_id)
        WHERE member.root_id = completed.root_id
          AND NOT EXISTS (
              SELECT 1 FROM tree AS owned
              WHERE owned.root_id = completed.root_id AND owned.run_id = ancestor.run_id
          )
    )
)
SELECT tree.root_id, tree.run_id FROM tree JOIN eligible USING (root_id);
SELECT DISTINCT root_id FROM retention_members ORDER BY root_id;
SELECT count(*) AS deleted_root_count FROM (SELECT DISTINCT root_id FROM retention_members) AS roots;
DELETE FROM workflow_runs WHERE run_id IN (SELECT run_id FROM retention_members);
ROLLBACK;
```

## 隔离 PostgreSQL 演练

自动测试 `tests/integration/workflow/test_p3_retention.py` 使用受保护的
`WORKFLOW_TEST_DATABASE_URL`：仅允许 `127.0.0.1:15449/workflow_fix01_test`、用户
`workflow_test`，并查询 live `current_database()` / `current_user` 后才能建测试记录。
该 URL 只用于任务自有的一次性数据库，不能复用到部署环境。
测试包括根/后代/节点级联、严格边界、保护状态、异常回滚、等待锁时的真实并发写入、
事务内幽灵 INSERT 冲突、跨根归属冲突的整树保留、缺失祖先与内部环，以及本文 SQL 的预览与回滚演练；结果另见任务报告。
