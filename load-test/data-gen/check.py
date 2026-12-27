import os
import re
import pymysql

DB = dict(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", 3308)),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", "1234"),
    database=os.getenv("DB_NAME", "perf"),
    charset="utf8mb4"
)

# 컬럼 COMMENT/DEFAULT는 비교에 쓰지 않아서 뺐습니다. 이름, 타입, NULL 여부만 비교합니다.
DDL = r"""
CREATE TABLE `notification` (
	`notification_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`from_member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`type` varchar(100) NULL,
	`is_read` boolean NOT NULL,
	`content` json NOT NULL,
	`sent_at` datetime NOT NULL
);

CREATE TABLE `banner_dismiss_log` (
	`banner_dismiss_log_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`banner_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`expires_at` datetime NOT NULL
);

CREATE TABLE `workout_history` (
	`workout_history_id` bigint NOT NULL,
	`chat_room_id` bigint NOT NULL,
	`workout_request_id` bigint NOT NULL,
	`member_one_id` bigint NOT NULL,
	`member_two_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`completed_at` datetime NOT NULL
);

CREATE TABLE `review_tag_count` (
	`review_tag_count_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`review_tag_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`count` int NOT NULL
);

CREATE TABLE `refresh_token` (
	`refresh_token_id` bigint NOT NULL,
	`refresh_token_uid` varchar(40) NOT NULL,
	`member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`status` varchar(40) NOT NULL,
	`expires_at` datetime NOT NULL,
	`device_id` varchar(100) NULL
);

CREATE TABLE `workout_partner` (
	`workout_partner_id` bigint NOT NULL,
	`member_one_id` bigint NOT NULL,
	`member_two_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`_active_check` boolean NULL
);

CREATE TABLE `workout_reward_claim` (
	`workout_reward_claim_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`created_by` varchar(100) NOT NULL,
	`updated_by` varchar(100) NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`phone_number` varchar(50) NOT NULL,
	`workout_count` int NOT NULL,
	`is_privacy_agreed` boolean NOT NULL,
	`coupon_status` varchar(50) NOT NULL,
	`coupon_type` varchar(30) NOT NULL
);

CREATE TABLE `api_stat` (
	`api_stat_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`stat_date` date NOT NULL,
	`method` varchar(20) NOT NULL,
	`path` varchar(255) NOT NULL,
	`count` bigint NOT NULL
);

CREATE TABLE `fcm_token` (
	`fcm_token_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`device_id` varchar(100) NOT NULL,
	`token` varchar(500) NOT NULL,
	`status` varchar(40) NOT NULL,
	`platform` varchar(30) NOT NULL,
	`_active_check` boolean NULL
);

CREATE TABLE `member` (
	`member_id` bigint NOT NULL,
	`member_withdraw_reason_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`email` varchar(100) NOT NULL,
	`password` varchar(255) NOT NULL,
	`role` varchar(20) NOT NULL,
	`provider` varchar(20) NULL,
	`provider_id` varchar(100) NULL,
	`signup_at` datetime NULL,
	`nickname` varchar(100) NULL,
	`intro` varchar(1000) NULL,
	`gender` varchar(100) NULL,
	`birthday` date NULL,
	`height` int NULL,
	`weight` int NULL,
	`workout_goal` varchar(100) NULL,
	`workout_style` varchar(100) NULL,
	`workout_experience` varchar(100) NULL,
	`score` double NOT NULL,
	`_active_check` boolean NULL
);

CREATE TABLE `workout_request` (
	`workout_request_id` bigint NOT NULL,
	`chat_message_id` bigint NOT NULL,
	`from_member_id` bigint NOT NULL,
	`to_member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`status` varchar(50) NOT NULL,
	`location` varchar(50) NOT NULL,
	`scheduled_at` datetime NOT NULL,
	`requested_at` datetime NOT NULL
);

CREATE TABLE `chat_notice_message` (
	`chat_notice_message_id` bigint NOT NULL,
	`chat_message_id` bigint NOT NULL,
	`workout_history_id` bigint NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`type` varchar(100) NOT NULL
);

CREATE TABLE `review_tag` (
	`review_tag_id` bigint NOT NULL,
	`review_category_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`display_text` varchar(100) NOT NULL,
	`seq` int NOT NULL
);

CREATE TABLE `active_member_stat` (
	`active_member_stat_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`stat_date` date NOT NULL
);

CREATE TABLE `app_feedback` (
	`app_feedback_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`created_by` varchar(100) NOT NULL,
	`updated_by` varchar(100) NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`coupon_status` varchar(50) NOT NULL,
	`rating` int NOT NULL,
	`pain_point` varchar(500) NOT NULL,
	`improvement` varchar(500) NULL,
	`is_privacy_agreed` boolean NOT NULL,
	`phone_number` varchar(50) NULL
);

CREATE TABLE `message_read_status` (
	`message_read_status_id` bigint NOT NULL,
	`chat_room_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`chat_message_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`is_read` boolean NOT NULL
);

CREATE TABLE `report` (
	`report_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`report_reason_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`target_type` varchar(100) NOT NULL,
	`description` text NULL,
	`reported_at` datetime NOT NULL
);

CREATE TABLE `address` (
	`address_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`si_do` varchar(50) NOT NULL,
	`si_gun_gu` varchar(100) NOT NULL,
	`eup_myeon_dong` varchar(100) NOT NULL,
	`lat` double NOT NULL,
	`lng` double NOT NULL,
	`full_address` varchar(255) NOT NULL
);

CREATE TABLE `favorite` (
	`favorite_id` bigint NOT NULL,
	`from_member_id` bigint NOT NULL,
	`to_member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL
);

CREATE TABLE `chat_message` (
	`chat_message_id` bigint NOT NULL,
	`member_id` bigint NULL,
	`chat_room_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`type` varchar(50) NOT NULL,
	`content` text NULL,
	`sent_at` datetime NOT NULL
);

CREATE TABLE `review` (
	`review_id` bigint NOT NULL,
	`from_member_id` bigint NOT NULL,
	`to_member_id` bigint NOT NULL,
	`workout_history_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`is_private` boolean NOT NULL,
	`type` varchar(20) NOT NULL,
	`score` double NOT NULL,
	`content` varchar(1000) NULL,
	`posted_at` datetime NOT NULL
);

CREATE TABLE `workout_time` (
	`workout_time_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`name` varchar(100) NOT NULL
);

CREATE TABLE `chat_participant` (
	`chat_participant_id` bigint NOT NULL,
	`chat_room_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL
);

CREATE TABLE `review_category` (
	`review_category_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`display_text` varchar(100) NOT NULL,
	`seq` int NOT NULL
);

CREATE TABLE `workout_partner_request` (
	`workout_partner_request_id` bigint NOT NULL,
	`from_member_id` bigint NOT NULL,
	`to_member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`status` varchar(50) NOT NULL,
	`requested_at` datetime NOT NULL,
	`content` varchar(100) NOT NULL,
	`responded_at` datetime NULL
);

CREATE TABLE `recommendation_app_feedback_dismiss_log` (
	`recommendation_app_feedback_dismiss_log_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`expires_at` datetime NOT NULL
);

CREATE TABLE `term` (
	`term_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`name` varchar(100) NOT NULL,
	`is_agreed` boolean NOT NULL
);

CREATE TABLE `chat_room_report` (
	`chat_room_report_id` bigint NOT NULL,
	`report_id` bigint NOT NULL,
	`chat_room_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL
);

CREATE TABLE `banner` (
	`banner_id` bigint NOT NULL,
	`image_id` bigint NOT NULL,
	`created_by` varchar(100) NOT NULL,
	`updated_by` varchar(100) NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`banner_type` varchar(50) NOT NULL,
	`display_status` varchar(50) NOT NULL
);

CREATE TABLE `member_image` (
	`member_image_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`image_id` bigint NOT NULL,
	`created_at` datetime NULL,
	`updated_at` datetime NULL,
	`deleted_at` datetime NULL,
	`seq` int NULL,
	`type` varchar(100) NOT NULL
);

CREATE TABLE `image` (
	`image_id` bigint NOT NULL,
	`created_at` datetime NULL,
	`updated_at` datetime NULL,
	`deleted_at` datetime NULL,
	`url` VARCHAR(2048) NOT NULL
);

CREATE TABLE `review_tag_relation` (
	`review_tag_relation_id` bigint NOT NULL,
	`review_id` bigint NOT NULL,
	`review_tag_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL
);

CREATE TABLE `chat_room` (
	`chat_room_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`type` varchar(50) NOT NULL,
	`last_message_at` datetime NULL
);

CREATE TABLE `member_withdraw_reason` (
	`member_withdraw_reason_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`reason_type` varchar(100) NOT NULL,
	`display_text` varchar(200) NOT NULL,
	`seq` int NOT NULL
);

CREATE TABLE `review_reminder_log` (
	`review_reminder_log_id` bigint NOT NULL,
	`workout_history_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`type` varchar(50) NOT NULL,
	`sent_at` datetime NOT NULL
);

CREATE TABLE `report_reason` (
	`report_reason_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL,
	`target_type` varchar(100) NULL,
	`reason_type` varchar(100) NOT NULL,
	`display_text` varchar(200) NOT NULL,
	`seq` int NOT NULL
);

CREATE TABLE `workout_request_snapshot` (
	`workout_request_snapshot_id` bigint NOT NULL,
	`workout_request_id` bigint NOT NULL,
	`chat_message_id` bigint NOT NULL,
	`from_member_id` bigint NOT NULL,
	`to_member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`snapshot_created_at` datetime NOT NULL,
	`snapshot_updated_at` datetime NOT NULL,
	`status` varchar(50) NOT NULL,
	`location` varchar(50) NOT NULL,
	`scheduled_at` datetime NOT NULL,
	`requested_at` datetime NOT NULL
);

CREATE TABLE `member_report` (
	`member_report_id` bigint NOT NULL,
	`report_id` bigint NOT NULL,
	`member_id` bigint NOT NULL,
	`created_at` datetime NOT NULL,
	`updated_at` datetime NOT NULL,
	`deleted_at` datetime NULL
);
"""


def norm_type(raw):
    t = re.sub(r"\s+", "", raw.strip().lower())
    if t in ("boolean", "bool", "tinyint(1)"):
        return "tinyint(1)"
    return re.sub(r"^(bigint|int|smallint|mediumint)\(\d+\)", r"\1", t)


def parse_ddl(ddl):
    tables = {}
    for m in re.finditer(r"CREATE TABLE\s+`(\w+)`\s*\((.*?)\n\)\s*;", ddl, re.S | re.I):
        cols = {}
        for line in m.group(2).splitlines():
            line = line.strip().rstrip(",")
            if not line.startswith("`"):
                continue
            name = re.match(r"`(\w+)`", line).group(1)
            rest = line[len(name) + 2:]
            tm = re.match(r"\s*([A-Za-z]+(?:\s*\([^)]*\))?)", rest)
            cols[name] = {
                "type": norm_type(tm.group(1)) if tm else "",
                "nullable": "NOT NULL" not in rest.upper(),
            }
        tables[m.group(1)] = cols
    return tables


def fetch_actual():
    conn = pymysql.connect(**DB)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name, column_name, column_type, is_nullable "
            "FROM information_schema.columns WHERE table_schema=%s",
            (DB["database"],),
        )
        actual = {}
        for t, c, ctype, nl in cur.fetchall():
            actual.setdefault(t.lower(), {})[c.lower()] = {
                "type": norm_type(ctype),
                "nullable": nl == "YES",
            }
        cur.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema=%s AND table_type='BASE TABLE'",
            (DB["database"],),
        )
        tables = {r[0].lower() for r in cur.fetchall()}
    conn.close()
    return actual, tables


def main():
    expected = parse_ddl(DDL)
    actual, db_tables = fetch_actual()
    print(f"DDL 테이블 {len(expected)}개 / DB 테이블 {len(db_tables)}개\n")
    diff = 0

    for table, cols in expected.items():
        if table.lower() not in db_tables:
            print(f"[테이블 없음] {table}")
            diff += 1
            continue
        act = actual.get(table.lower(), {})
        msgs = []
        for col, exp in cols.items():
            a = act.get(col.lower())
            if a is None:
                msgs.append(f"  - 컬럼 누락: {col} ({exp['type']})")
                continue
            if exp["type"] != a["type"]:
                msgs.append(f"  - 타입 불일치: {col}  DDL={exp['type']} / DB={a['type']}")
            if exp["nullable"] != a["nullable"]:
                msgs.append(
                    f"  - NULL 불일치: {col}  "
                    f"DDL={'NULL' if exp['nullable'] else 'NOT NULL'} / "
                    f"DB={'NULL' if a['nullable'] else 'NOT NULL'}"
                )
        exp_lower = {c.lower() for c in cols}
        for col in act:
            if col not in exp_lower:
                msgs.append(f"  - DDL에 없는 추가 컬럼: {col} ({act[col]['type']})")
        if msgs:
            print(f"[{table}]")
            print("\n".join(msgs), end="\n\n")
            diff += len(msgs)

    for t in sorted(db_tables - {t.lower() for t in expected}):
        print(f"[DDL에 없는 추가 테이블] {t}")
        diff += 1

    print("✅ 일치합니다." if diff == 0 else f"❌ 차이 {diff}건")


if __name__ == "__main__":
    main()