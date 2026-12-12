package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.domain.member.entity.Member
import kr.co.fitview.api.app.domain.member.repository.MemberRepository
import kr.co.fitview.api.app.domain.stat.entity.ActiveMemberStat
import kr.co.fitview.api.app.domain.stat.repository.ActiveMemberStatRepository
import kr.co.fitview.api.app.global.redis.service.RedisService
import kr.co.fitview.api.app.global.time.Time
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Propagation
import org.springframework.transaction.annotation.Transactional
import java.time.LocalDate
import java.time.LocalDateTime

@Service
@Transactional
class ActiveMemberStatService(
    private val activeMemberStatRepository: ActiveMemberStatRepository,
    private val memberRepository: MemberRepository,
    private val redisService: RedisService,
    private val time: Time
) {

    @Transactional(propagation = Propagation.NOT_SUPPORTED)
    fun saveActiveMemberStat(memberId: Long) {
        redisService.saveActiveMemberStat(
            statDate = time.nowLocalDate,
            memberId = memberId,
            now = time.nowLocalDateTime
        )
    }

    fun saveAllFromRedis(statDate: LocalDate) {
        val activeMembers = redisService.getActiveMembers(statDate)
        if (activeMembers.isEmpty()) return

        val existingStats = activeMemberStatRepository.findAllByStatDate(statDate)
        val existingMemberMap = existingStats.associateBy { it.member?.id }

        updateExistingActiveMembers(existingMemberMap, activeMembers)
        insertNewActiveMembers(statDate, existingMemberMap.keys, activeMembers)
    }

    private fun updateExistingActiveMembers(
        existingMemberMap: Map<Long?, ActiveMemberStat>,
        activeMembers: Map<Long, LocalDateTime>
    ) {
        activeMembers.forEach { (memberId, lastActiveAt) ->
            val existingStat = existingMemberMap[memberId]
            if (existingStat != null) {
                activeMemberStatRepository.updateUpdatedAt(existingStat.id!!, lastActiveAt)
            }
        }
    }

    private fun insertNewActiveMembers(
        statDate: LocalDate,
        existingMemberIds: Set<Long?>,
        activeMembers: Map<Long, LocalDateTime>
    ) {
        val newMemberEntries = activeMembers.filterKeys { it !in existingMemberIds }
        if (newMemberEntries.isEmpty()) return

        val membersById = memberRepository.findAllById(newMemberEntries.keys).associateBy { it.id }

        val newStats = newMemberEntries.mapNotNull { (memberId, lastActiveAt) ->
            val member = membersById[memberId] ?: return@mapNotNull null
            createActiveMemberStat(member, statDate, lastActiveAt)
        }

        if (newStats.isNotEmpty()) {
            activeMemberStatRepository.saveAll(newStats)
        }
    }

    private fun createActiveMemberStat(
        member: Member,
        statDate: LocalDate,
        lastActiveAt: LocalDateTime
    ): ActiveMemberStat {
        val stat = ActiveMemberStat.of(member, statDate)
        stat.createdAt = lastActiveAt
        stat.updatedAt = lastActiveAt
        return stat
    }

}
