package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.domain.member.repository.MemberRepository
import kr.co.fitview.api.app.domain.stat.entity.ActiveMemberStat
import kr.co.fitview.api.app.domain.stat.repository.ActiveMemberStatRepository
import kr.co.fitview.api.app.global.redis.service.RedisService
import kr.co.fitview.api.app.global.time.Time
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.time.LocalDate

@Service
@Transactional(readOnly = true)
class ActiveMemberStatService(
    private val activeMemberStatRepository: ActiveMemberStatRepository,
    private val memberRepository: MemberRepository,
    private val redisService: RedisService,
    private val time: Time
) {

    fun saveActiveMemberStat(memberId: Long) {
        redisService.saveActiveMemberStat(
            statDate = time.nowLocalDate,
            memberId = memberId,
            now = time.nowLocalDateTime
        )
    }

    @Transactional
    fun saveAllFromRedis(statDate: LocalDate) {
        val activeMembers = redisService.getActiveMembers(statDate)
        if (activeMembers.isEmpty()) return

        val existingStats = activeMemberStatRepository.findAllByStatDate(statDate)
        val existingMemberMap = existingStats.associateBy { it.member?.id }

        val newMemberIds = activeMembers.keys.filter { it !in existingMemberMap }
        val memberMap = if (newMemberIds.isNotEmpty()) {
            memberRepository.findAllById(newMemberIds).associateBy { it.id }
        } else {
            emptyMap()
        }

        val newStats = mutableListOf<ActiveMemberStat>()

        activeMembers.forEach { (memberId, lastActiveAt) ->
            val existingStat = existingMemberMap[memberId]
            if (existingStat != null) {
                activeMemberStatRepository.updateUpdatedAt(existingStat.id!!, lastActiveAt)
            } else {
                val member = memberMap[memberId]
                if (member != null) {
                    val stat = ActiveMemberStat.of(member, statDate)
                    stat.createdAt = lastActiveAt
                    stat.updatedAt = lastActiveAt
                    newStats.add(stat)
                }
            }
        }

        if (newStats.isNotEmpty()) {
            activeMemberStatRepository.saveAll(newStats)
        }
    }

}
