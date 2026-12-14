package kr.co.fitview.api.app.domain.stat.test

import org.springframework.data.jpa.repository.JpaRepository

interface ActiveMemberLogRepository : JpaRepository<ActiveMemberLog, Long> {

}