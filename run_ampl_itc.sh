#!/bin/bash

PROBLEM=$1 # sectioning | scheduling | complete
INSTANCE_FILEPATH=$2
BASE_INSTANCE=$(basename ${INSTANCE_FILEPATH} .xml)

print_usage() {
    echo "bash run_ampl_itc.sh <PROBLEM=sectioning|scheduling> <INSTANCE>";
    echo "e.g: bash run_ampl_itc.sh sectioning itc19_reduced_instances/muni-fsps-spr17c_reduced.csv"
}

make_sectioning() {
    find -maxdepth 1 -type l -delete
    ln -s ../${INSTANCE_FILEPATH} .
    ln -s ../models/itc19_sectioning/modelo* .
    find -maxdepth 1 -type l -ls
}

make_scheduling() {
    find -maxdepth 1 -type l -delete
    ln -s ../${INSTANCE_FILEPATH} .
    ln -s ../models/itc19_schedule/modelo* .
    find -maxdepth 1 -type l -ls
}

make_complete() {
    find -maxdepth 1 -type l -delete
    ln -s ../${INSTANCE_FILEPATH} .
    ln -s ../models/itc19_complete/modelo* .
    find -maxdepth 1 -type l -ls
}

echo "Activating python environment..."
source memo/bin/activate

echo "[[ "$PROBLEM" != complete ]] && python parse_instance.py itc ${INSTANCE_FILEPATH} itc19_reduced_instances/sectioning/ itc19_reduced_instances/schedule/ 2>&1"
[[ "$PROBLEM" != complete ]] && python parse_instance.py itc ${INSTANCE_FILEPATH} itc19_reduced_instances/sectioning/ itc19_reduced_instances/schedule/ 2>&1
 

cd ampl.linux-intel64

case $PROBLEM in
    sectioning)
        make_sectioning
        
        SECTIONING_INSTANCE=../itc19_reduced_instances/sectioning/${BASE_INSTANCE}_sectioning.dat
        TMP="modelo_${BASE_INSTANCE}.run"
        echo "python ../set_instance_filename.py modelo.run ${SECTIONING_INSTANCE} > ${TMP}"
        python ../set_instance_filename.py modelo.run ${SECTIONING_INSTANCE} > ${TMP}
        
        SECTION_OUTPUT=${BASE_INSTANCE}_sections.csv
        PENDING_OUTPUT=${BASE_INSTANCE}_pending.csv
        DETAIL_OUTPUT=${BASE_INSTANCE}_detail.csv

        echo "(./ampl ${TMP} > ../itc19_results/sectioning/OUT_AMPL_${BASE_INSTANCE} 2>&1; rm ${TMP}) &"
        (
            ./ampl ${TMP} > ../itc19_results/sectioning/OUT_AMPL_${BASE_INSTANCE} 2>&1
            
            mv ${SECTION_OUTPUT} ${PENDING_OUTPUT} ${DETAIL_OUTPUT} ../itc19_results/sectioning/
        
            rm -f ${TMP}
            find -maxdepth 1 -type l -delete    
        ) &
        ;;

    scheduling)
        make_scheduling

        (
            cd ..
            echo "python parse_instance.py itc --clear ${BASE_INSTANCE}"
            python parse_instance.py itc --clear ${BASE_INSTANCE}
        )

        SCHEDULING_INSTANCE="../itc19_reduced_instances/schedule/${BASE_INSTANCE}_scheduling.dat"

        TMP="modelo_${BASE_INSTANCE}.run"
        echo "python ../set_instance_filename.py modelo.run ${SCHEDULING_INSTANCE} > ${TMP}"
        python ../set_instance_filename.py modelo.run ${SCHEDULING_INSTANCE} > ${TMP}

        SCHEDULE_OUTPUT=${BASE_INSTANCE}_schedule.csv

        echo "(./ampl ${TMP} > ../itc19_results/scheduling/OUT_AMPL_${BASE_INSTANCE} 2>&1; rm ${TMP}) &"
        (
            ./ampl ${TMP} > ../itc19_results/scheduling/OUT_AMPL_${BASE_INSTANCE} 2>&1
            
            mv ${SCHEDULE_OUTPUT} ../itc19_results/scheduling/
        
            rm -f ${TMP}
            find -maxdepth 1 -type l -delete    
        ) &

        ;;
    complete)
        make_complete

        (
            cd ..
            echo "python parse_instance.py itc --complete ${BASE_INSTANCE}"
            python parse_instance.py itc ${INSTANCE_FILEPATH} --complete
        )

        COMPLETE_INSTANCE="../itc19_reduced_instances/complete/${BASE_INSTANCE}_complete.dat"

        TMP="modelo_${BASE_INSTANCE}.run"
        echo "python ../set_instance_filename.py modelo.run ${COMPLETE_INSTANCE} > ${TMP}"
        python ../set_instance_filename.py modelo.run ${COMPLETE_INSTANCE} > ${TMP}
        
        echo "(./ampl ${TMP} > ../itc19_results/complete/OUT_AMPL_${BASE_INSTANCE} 2>&1; rm ${TMP}) &"
        (
            ./ampl ${TMP} > ../itc19_results/complete/OUT_AMPL_${BASE_INSTANCE} 2>&1
            
            mv ${BASE_INSTANCE}_complete_*.csv ../itc19_results/complete/   
            
            rm -f ${TMP}
            find -maxdepth 1 -type l -delete    
        ) &
        ;;
        #make_scheduling
        # clean 
    # multi)
    #     make_multi
    #     instances=( *.dat )
    #     for file in "${instances[@]}"; do
    #         [[ "$file" == OUT_AMPL_* ]] && continue
    #         if [[ -e $file ]]; then
    #             TMP="runnermulti_${file%.dat}.run"
    #             echo "python ../set_instance_filename.py runnermulti.run $file > $TMP"
    #             python ../set_instance_filename.py runnermulti.run $file > $TMP
    #             echo "(nohup ./ampl $TMP > ../results_ampl_sat/OUT_AMPL_${file%.dat}vFinal 2>&1; rm $TMP) &"
    #             (nohup ./ampl $TMP > ../results_ampl_sat/OUT_AMPL_${file%.dat}vFinal 2>&1; rm $TMP) & 
    #         fi
    #     done
    #     ;;
    *) print_usage && exit 0 ;;
esac
