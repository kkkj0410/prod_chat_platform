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

    fun findAllByStatDate(statDate: LocalDate): List<ActiveMemberStat>

    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("UPDATE ActiveMemberStat a SET a.updatedAt = :updatedAt WHERE a.id = :id")
    fun updateUpdatedAt(@Param("id") id: Long, @Param("updatedAt") updatedAt: LocalDateTime): Int

}
