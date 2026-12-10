package kr.co.fitview.api.app.domain.stat.repository

import kr.co.fitview.api.app.domain.stat.entity.ActiveMemberStat
import org.springframework.data.jpa.repository.JpaRepository
import org.springframework.data.jpa.repository.Modifying
import org.springframework.data.jpa.repository.Query
import org.springframework.data.repository.query.Param
import java.time.LocalDate
import java.time.LocalDateTime

interface ActiveMemberStatRepository : JpaRepository<ActiveMemberStat, Long>, ActiveMemberStatRepositoryCustom {

    fun findByStatDateAndMemberId(statDate: LocalDate, memberId: Long): ActiveMemberStat?

    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query(
        value = """
        INSERT INTO active_member_stat (stat_date, member_id, created_at, updated_at)
        VALUES (:statDate, :memberId, :now, :now)
        ON DUPLICATE KEY UPDATE updated_at = :now
    """,
        nativeQuery = true
    )
    fun upsert(
        @Param("statDate") statDate: LocalDate,
        @Param("memberId") memberId: Long,
        @Param("now") now: LocalDateTime
    ): Int

}