package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.domain.stat.repository.ActiveMemberStatRepository
import kr.co.fitview.api.app.global.time.Time
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional


@Service
@Transactional(readOnly = true)
class ActiveMemberStatService(
    private val activeMemberStatRepository: ActiveMemberStatRepository,
    private val time: Time
) {

    @Transactional
    fun saveActiveMemberStat(memberId: Long): Int {
        return activeMemberStatRepository.upsert(
            statDate = time.nowLocalDate,
            memberId = memberId,
            now = time.nowLocalDateTime
        )
    }

}